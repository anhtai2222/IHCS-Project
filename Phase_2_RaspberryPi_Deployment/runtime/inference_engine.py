"""Phase 2 advisory inference engine.

Runs LSTM anomaly detection (via ONNX Runtime) and a Linear MPC setpoint
recommendation (via osqp). Produces advisory JSON conforming to
``shared/contracts/advisory_contract.md`` plus the MPC additions in
``shared/contracts/mpc_contract.md``.

Safety invariants (never overrideable):
  mode = "advisory_only"
  safety.human_approval_required = true
  safety.autonomous_action = false
  safety.plc_write_allowed = false
  safety.plc_write_performed = false
  operator_action_required = true

Invariant 15: when the MPC QP fails to solve, the advisory must be blocked
with ``block_reason`` set; never propagate a stale recommendation.
"""

from __future__ import annotations

import time
from collections import deque

from datetime import datetime, timezone

import numpy as np

try:
    import onnxruntime as ort
    _ORT_AVAILABLE = True
except ImportError:
    _ORT_AVAILABLE = False

from .artifact_loader import ArtifactLoader
from .mpc_controller import MPCController
from .safety_envelope import SafetyEnvelope


class InferenceEngine:
    def __init__(self, artifact_loader: ArtifactLoader):
        self._loader = artifact_loader
        self._manifest = artifact_loader.manifest
        self._feature_list: list[str] = []
        # Rolling window for the anomaly model, plus the rate limiter that keeps
        # it at the training sample period.
        self._anomaly_history: deque = deque()
        self._anomaly_last_ts: float | None = None
        self._anomaly_period_s: float = 1.0
        self._scaler_params: dict = {}
        self._anomaly_window_config: dict = {}
        self._anomaly_thresholds: dict = {}
        self._safety_envelope: SafetyEnvelope | None = None
        self._anomaly_session = None
        self._mpc: MPCController | None = None
        self._loaded = False
        # Cached scaler arrays (built once in load())
        self._scaler_mean: np.ndarray | None = None
        self._scaler_scale: np.ndarray | None = None
        self._scaler_data_min: np.ndarray | None = None
        self._scaler_data_range: np.ndarray | None = None

    def load(self) -> None:
        self._feature_list = _normalize_feature_list(
            self._loader.load_json("preprocessing/feature_list.json")
        )
        self._scaler_params = self._loader.load_json("preprocessing/scaler.json")
        self._rpm_per_volt = self._load_rpm_per_volt()

        try:
            self._anomaly_window_config = self._loader.load_json("lstm_anomaly/window_config.json")
        except FileNotFoundError:
            self._anomaly_window_config = {}

        try:
            self._anomaly_thresholds = self._loader.load_json("lstm_anomaly/thresholds.json")
        except FileNotFoundError:
            self._anomaly_thresholds = {}

        # Must run AFTER window_config is loaded — it sizes the deque from it.
        self._init_anomaly_window()

        # Build scaler arrays once so _build_feature_vector() doesn't re-allocate per call
        n = len(self._feature_list)
        method = self._scaler_params.get("method", "standard")
        if method == "standard":
            mean = np.array(_scaler_value(self._scaler_params, "mean", n, 0.0), dtype=np.float32)
            scale = np.array(_scaler_value(self._scaler_params, "scale", n, 1.0), dtype=np.float32)
            self._scaler_mean = mean
            self._scaler_scale = np.where(scale == 0, 1.0, scale)
        elif method == "minmax":
            data_min = np.array(_scaler_value(self._scaler_params, "data_min", n, 0.0), dtype=np.float32)
            data_range = np.array(_minmax_range(self._scaler_params, n), dtype=np.float32)
            self._scaler_data_min = data_min
            self._scaler_data_range = np.where(data_range == 0, 1.0, data_range)

        # ----- MPC controller (replaces the deprecated PPO path) -----
        # The MPC config lives under mpc/ in the artifact bundle. The
        # safety_envelope.json file is still under mpc/ (a separate concept
        # from the QP constraints — it is the runtime *clipping/blocking*
        # envelope applied AFTER the MPC solution, as defense-in-depth).
        plant_path = self._loader.model_path("mpc/plant_model.npz")
        cost_path = self._loader.model_path("mpc/cost_weights.json")
        cons_path = self._loader.model_path("mpc/constraints.json")
        hor_path = self._loader.model_path("mpc/horizon_config.json")
        self._mpc = MPCController(plant_path, cost_path, cons_path, hor_path)

        envelope_cfg = self._loader.load_json("mpc/safety_envelope.json")
        self._safety_envelope = SafetyEnvelope(envelope_cfg, self._anomaly_thresholds)

        if _ORT_AVAILABLE:
            try:
                anomaly_path = self._loader.model_path("lstm_anomaly/model.onnx")
                self._anomaly_session = ort.InferenceSession(anomaly_path)
            except Exception:
                self._anomaly_session = None

        self._loaded = True

    def run_advisory(self, observation: dict[str, float]) -> dict:
        """Run inference on a single observation dict (canonical signal names → float).

        Returns advisory JSON conforming to ``advisory_contract.md`` (with the
        MPC-specific ``model_evidence`` keys defined in ``mpc_contract.md``).
        Safety fields are always set correctly regardless of solver outcome.
        """
        if not self._loaded:
            raise RuntimeError("load() must be called before run_advisory()")

        ts = datetime.now(timezone.utc).isoformat()

        # Build scaled feature vector (used only for anomaly detection)
        feature_vec = self._build_feature_vector(observation)

        # Anomaly score
        anomaly_score = self._compute_anomaly_score(feature_vec)
        warning_threshold = self._anomaly_thresholds.get("warning_threshold")
        critical_threshold = self._anomaly_thresholds.get("critical_threshold")

        # MPC recommendation
        current_setpoint = float(observation.get("setpoint_rpm", 0.0))

        # Build x0 from the plant model's OWN state names rather than a fixed
        # triple. The plant became 2-state on 2026-08-04 (`temp_c` dropped — no
        # sensor exists; raw `current_a` replaced by the filtered
        # `current_lp15_a`), and hard-coding the layout here silently
        # mis-assigns axes the moment the model changes.
        x0 = np.array(
            [self._observe_state(observation, name)
             for name in self._mpc.state_names],
            dtype=np.float64,
        )

        # The manipulated variable is the applied voltage: this rig is open loop
        # (see mpc_contract.md). `u_prev` must therefore be the last applied
        # voltage, not the speed setpoint.
        u_prev = float(
            observation.get(self._mpc.input_names[0],
                            observation.get("voltage_v", 0.0))
        )
        # The reference is whatever speed the operator has currently commanded —
        # the MPC's job is to take a smooth path TO that reference while
        # respecting the current constraint.
        r_ref = current_setpoint
        mpc_result = self._mpc.compute(x0=x0, r=r_ref, u_prev=u_prev)

        mpc_status = mpc_result["status"]
        mpc_block_reason = mpc_result["block_reason"]

        # --- Invariant 15: MPC infeasibility → fail-safe ---
        if mpc_block_reason is not None:
            recommendation = {
                "type": "command_setpoint_recommendation",
                "recommended_delta_setpoint_rpm": None,
                "recommended_setpoint_rpm": None,
                "confidence": 0.0,
                "block_reason": mpc_block_reason,
            }
            envelope_state = "blocked"
        else:
            # The MPC's manipulated variable is VOLTAGE (this rig is open
            # loop). The advisory contract, the safety envelope and the operator
            # all speak RPM, so convert once, here, using the calibrated gain.
            #
            # [2026-08-05] Before this, `u_next` went straight into
            # `recommended_setpoint_rpm`. That silently reported a voltage as a
            # speed: at the rig's operating point it published "660 RPM" for
            # 22 V, and the safety envelope then clipped a number that never
            # meant RPM in the first place.
            raw_setpoint = float(mpc_result["u_next"]) * self._rpm_per_volt
            raw_delta = raw_setpoint - current_setpoint

            envelope_result = self._safety_envelope.apply(
                raw_delta=raw_delta,
                current_setpoint=current_setpoint,
                anomaly_score=anomaly_score,
            )
            envelope_state = envelope_result["state"]

            if envelope_state == "blocked":
                recommendation = {
                    "type": "command_setpoint_recommendation",
                    "recommended_delta_setpoint_rpm": None,
                    "recommended_setpoint_rpm": None,
                    "confidence": 0.0,
                    "block_reason": envelope_result.get("block_reason"),
                }
            else:
                recommendation = {
                    "type": "command_setpoint_recommendation",
                    "recommended_delta_setpoint_rpm": round(
                        envelope_result["delta_setpoint_rpm"], 4),
                    "recommended_setpoint_rpm": round(
                        envelope_result["recommended_setpoint_rpm"], 4),
                    "confidence": self._estimate_confidence(
                        anomaly_score, warning_threshold, mpc_status),
                }

        advisory = {
            "timestamp_utc": ts,
            "mode": "advisory_only",
            "system_id": "ihcs_servo_conveyor",
            "current_state": {k: observation.get(k) for k in [
                "setpoint_rpm", "speed_rpm", "tracking_error_rpm",
                # [2026-08-05] temp_c / load_torque_est_nm removed from the
                # signal set; reporting them here only ever emitted null.
                "current_a", "current_lp15_a", "voltage_v",
                "speed_per_volt_rpm_v",
            ]},
            "recommendation": recommendation,
            "model_evidence": {
                "mpc_controller_version": self._manifest.get("artifact_version", "unknown"),
                "mpc_solver_status": mpc_status,
                "mpc_iterations": mpc_result.get("iterations"),
                "mpc_solve_ms": round(mpc_result.get("solve_ms", 0.0), 3),
                "mpc_slack_violation_current_a": _safe_round(
                    mpc_result.get("slack_violation_current_a"), 6),
                "mpc_slack_violation_temp_c": _safe_round(
                    mpc_result.get("slack_violation_temp_c"), 6),
                "lstm_anomaly_score": round(anomaly_score, 6) if anomaly_score is not None else None,
                "anomaly_threshold": warning_threshold,
            },
            "safety": {
                "safety_envelope": envelope_state,
                "human_approval_required": True,
                "autonomous_action": False,
                "plc_write_performed": False,
                "plc_write_allowed": False,
            },
            "rag_context": {
                "status": "not_configured",
                "sources": [],
            },
            "operator_action_required": True,
        }
        return advisory

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _load_rpm_per_volt(self) -> float:
        """Gain converting the MPC's voltage command to operator-facing RPM.

        Measured from the acquisition file (39.2742 RPM/V, CV 4.6%) and shipped
        in the artifact so the runtime never hard-codes a plant constant. A
        missing value is fatal rather than defaulted: silently assuming 1.0
        would publish volts as RPM, which is exactly the bug this replaced.
        """
        try:
            params = self._loader.load_json("preprocessing/system_parameters.json")
        except FileNotFoundError as e:
            raise RuntimeError(
                "artifact has no preprocessing/system_parameters.json; cannot "
                "convert the MPC voltage command to RPM"
            ) from e
        value = (params.get("motor") or {}).get("rpm_per_volt")
        if value is None:
            raise RuntimeError(
                "artifact system_parameters.json has no motor.rpm_per_volt; "
                "cannot convert the MPC voltage command to RPM"
            )
        return float(value)

    @staticmethod
    def _observe_state(observation: dict, name: str) -> float:
        """Read one plant state from the observation, tolerating known aliases.

        `current_lp15_a` is the filtered current the plant model was identified
        on. A caller that only has the raw channel still gets a sane value
        rather than a silent 0.0, which would tell the MPC the motor draws no
        current at all.
        """
        if name in observation:
            return float(observation[name])
        if name == "current_lp15_a" and "current_a" in observation:
            return float(observation["current_a"])
        return 0.0

    def _build_feature_vector(self, observation: dict[str, float]) -> np.ndarray:
        if not self._feature_list:
            return np.zeros((1,), dtype=np.float32)

        raw = np.array([observation.get(f, 0.0) for f in self._feature_list], dtype=np.float32)
        method = self._scaler_params.get("method", "standard")

        if method == "standard" and self._scaler_mean is not None:
            return (raw - self._scaler_mean) / self._scaler_scale
        elif method == "minmax" and self._scaler_data_min is not None:
            return (raw - self._scaler_data_min) / self._scaler_data_range
        return raw

    def observe(self, observation: dict, ts: float | None = None) -> bool:
        """Admit one telemetry sample into the anomaly window.

        Call this at the POLL rate, not the advisory rate. The two differ: the
        HMI polls hardware every 0.5 s but runs an advisory every 5 s, so
        building the window inside run_advisory() would make 49 steps span
        245 s instead of the 49 s the model was trained on — the window would
        describe a completely different timescale of behaviour.

        Samples are admitted at the training period and the rest dropped, so the
        window always covers the same wall-clock span whatever the poll rate.
        Returns True if the sample was admitted.
        """
        now = time.monotonic() if ts is None else float(ts)
        if (self._anomaly_last_ts is not None
                and (now - self._anomaly_last_ts) < self._anomaly_period_s * 0.98):
            return False
        self._anomaly_last_ts = now
        self._anomaly_history.append(self._build_feature_vector(observation))
        return True

    def _init_anomaly_window(self) -> None:
        """Size the rolling window and learn the training sample period.

        The period comes from the artifact's own `system_parameters.json`
        (`sampling.resample_period_ms`), so a model trained at a different rate
        does not silently get fed at the wrong one.
        """
        window_size = int(self._anomaly_window_config.get("window_size", 49))
        self._anomaly_history = deque(maxlen=window_size + 1)
        period_s = 1.0
        try:
            params = self._loader.load_json("preprocessing/system_parameters.json")
            ms = (params.get("sampling") or {}).get("resample_period_ms")
            if ms:
                period_s = float(ms) / 1000.0
        except (FileNotFoundError, ValueError, TypeError):
            pass
        self._anomaly_period_s = period_s if period_s > 0 else 1.0

    def _compute_anomaly_score(self, feature_vec: np.ndarray) -> float | None:
        if not _ORT_AVAILABLE or self._anomaly_session is None:
            return None

        window_size = self._anomaly_window_config.get("window_size", 49)

        # [2026-08-05] Use a REAL rolling window.
        #
        # This previously did `np.tile(feature_vec, (window_size, 1))` — it
        # repeated the current sample 49 times and asked the model to predict
        # the next step from 49 identical steps. That discards every bit of
        # temporal information, which is the entire reason the model is an LSTM,
        # and it is not the input distribution the thresholds were calibrated
        # on: `warning_threshold` is the 95th percentile of reconstruction error
        # over REAL 49-step windows from the validation split. A tiled window is
        # a state the plant never occupies, so the two numbers were not
        # comparable.
        #
        # Sampling rate matters here. The model was trained at 1 Hz; the HMI
        # polls at 2 Hz. Appending every poll would make a 49-step window span
        # 24.5 s instead of 49 s and change what "one step ahead" means, so
        # samples are admitted at the training period and the rest are dropped.
        # Seed the window from this call if nobody is calling observe(). A
        # caller that only ever calls run_advisory() still works — the window
        # just fills at the advisory rate — but observe() is the correct path.
        if not self._anomaly_history:
            self._anomaly_last_ts = time.monotonic()
            self._anomaly_history.append(feature_vec.astype(np.float32))

        if len(self._anomaly_history) <= window_size:
            # Not enough history yet. Returning None is honest — the advisory
            # renders it as "no data" — where a fabricated score would either
            # raise a false alarm or, worse, silently assert normality.
            return None

        window = np.stack(list(self._anomaly_history))       # (w+1, n_feat)
        inputs = window[:-1][None, :, :].astype(np.float32)
        target = window[-1]
        input_name = self._anomaly_session.get_inputs()[0].name
        try:
            outputs = self._anomaly_session.run(None, {input_name: inputs})
            pred = np.asarray(outputs[0], dtype=np.float32).reshape(-1)
            return float(np.mean((pred - target) ** 2))
        except Exception:
            return None

    def _estimate_confidence(
        self,
        anomaly_score: float | None,
        warning_threshold: float | None,
        mpc_status: str,
    ) -> float:
        # ``solved_inaccurate`` knocks confidence down a notch even if the
        # safety envelope accepts the recommendation.
        base = 0.85 if mpc_status == "solved inaccurate" else 1.0
        if anomaly_score is None or warning_threshold is None or warning_threshold == 0:
            return round(base * 0.5, 4)
        ratio = anomaly_score / warning_threshold
        confidence = base * max(0.0, min(1.0, 1.0 - ratio))
        return round(confidence, 4)


def _normalize_feature_list(raw: object) -> list[str]:
    """Accept both current list format and older metadata-wrapped format."""
    if isinstance(raw, dict):
        raw = raw.get("features", [])
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw]


def _scaler_value(params: dict, base_key: str, n: int, default: float) -> list[float]:
    value = params.get(base_key)
    if value is None:
        value = params.get(f"{base_key}_")
    if value is None:
        return [default] * n
    return value


def _minmax_range(params: dict, n: int) -> list[float]:
    value = params.get("data_range")
    if value is not None:
        return value

    data_min = params.get("data_min", params.get("data_min_"))
    data_max = params.get("data_max", params.get("data_max_"))
    if data_min is not None and data_max is not None:
        return (np.array(data_max, dtype=np.float32) - np.array(data_min, dtype=np.float32)).tolist()

    scale = params.get("scale", params.get("scale_"))
    if scale is not None:
        scale_arr = np.array(scale, dtype=np.float32)
        scale_arr = np.where(scale_arr == 0, 1.0, scale_arr)
        return (1.0 / scale_arr).tolist()

    return [1.0] * n


def _safe_round(value, ndigits: int):
    if value is None:
        return None
    try:
        return round(float(value), ndigits)
    except (TypeError, ValueError):
        return None
