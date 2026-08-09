"""Compute and store derived signals in the IHCS SQLite historian.

Derived signals are quantities *computed* from ingested channels plus constants
in ``system_parameters.yaml``. None of them requires a sensor the rig does not
have — that is the rule for adding one.

[2026-08-04] Set revised against the real acquisition file. Five of the twelve
features in the previous set were measurably degenerate on real data and have
been removed (docs/technical/REAL_DATASET_FEATURE_SPEC.md §5):

  * ``load_torque_est_nm``  — corr 0.9886 with current_a, 12.9% clipped to zero
  * ``mech_power_w``        — inherits that dead torque estimate
  * ``efficiency_est``      — reached 1.296, i.e. >100% efficiency
  * ``tracking_error_integral_rpm_s`` — unbounded drift, std 571 rpm*s
  * ``resistance_est_ohm``  — median 770 ohm against a 20 ohm winding; it is 1/noise
  * ``thermal_margin_c``    — the rig has no temperature sensor at all

Three replacements were added, each verified to be non-collinear with the
existing set: ``current_lp15_a``, ``current_ripple_a`` and
``speed_per_volt_rpm_v``.

CAUSALITY: every derived signal here must be computable from samples at time
<= t. Phase 2 builds its input as ``observation.get(f, 0.0)`` one sample at a
time (``inference_engine.py``), so a centred window would be unimplementable at
runtime. The rolling features use TRAILING windows for that reason.
"""

import argparse
import json
import math
import sqlite3
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

import yaml


QUALITY_DERIVED = 2

# Guards against division by a near-zero denominator in the ratio-style signals.
_EPS_CURRENT_A = 1e-4
_EPS_POWER_W = 1e-6
_EPS_RPM = 1.0

# speed_per_volt_rpm_v is only defined once the motor is actually energised.
# Below this the ratio is 0/0 noise, not a health indicator.
_MIN_VOLTAGE_FOR_RATIO_V = 1.0

RPM_TO_RAD_S = 2.0 * math.pi / 60.0


def load_config(config_path: str) -> dict:
    with open(config_path) as f:
        return yaml.safe_load(f)


def derive_signals(db_path: str, config_path: str, run_id: str | None = None) -> dict:
    """
    Compute and insert derived signals for one or all runs.

    Returns a summary dict.
    """
    cfg = load_config(config_path)
    sys_params_path = cfg.get("configs", {}).get(
        "system_parameters", "Phase_1_PC_Training/configs/system_parameters.yaml"
    )
    derive_cfg = cfg.get("derive_signals", {})
    min_quality = int(derive_cfg.get("min_input_quality", 1))
    delta_first = derive_cfg.get("delta_first_sample", 0.0)
    integral_clamp_s = float(derive_cfg.get("error_integral_clamp_s", 100.0))
    integral_tau_s = float(derive_cfg.get("error_integral_tau_s", 60.0))
    default_dt = float(derive_cfg.get("default_dt_s", 1.0))

    sys_params = _load_system_parameters(db_path)
    sys_params["error_integral_clamp_s"] = integral_clamp_s
    sys_params["error_integral_tau_s"] = integral_tau_s
    sys_params["default_dt_s"] = default_dt
    sys_params["current_filter_window_s"] = float(
        derive_cfg.get("current_filter_window_s", 15.0)
    )

    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys=ON")
        signal_ids = _load_signal_ids(conn)
        run_ids = [run_id] if run_id else _all_run_ids(conn)
        summary = {"runs_processed": 0, "signals_derived": {}}

        for rid in run_ids:
            counts = _derive_for_run(conn, rid, signal_ids, sys_params,
                                     min_quality, delta_first)
            summary["runs_processed"] += 1
            for sig, cnt in counts.items():
                summary["signals_derived"][sig] = (
                    summary["signals_derived"].get(sig, 0) + cnt
                )

        conn.commit()

    _write_derivation_report(db_path, summary, run_ids, sys_params)
    return summary


def _load_system_parameters(db_path: str) -> dict:
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT param_key, param_value FROM system_parameters"
        ).fetchall()
    params = {k: v for k, v in rows}

    def _float(key: str, default=None):
        val = params.get(key)
        if val is None or val == "[TBD]":
            return default
        try:
            return float(val)
        except (ValueError, TypeError):
            return default

    return {
        "Kt": _float("Kt"),
        "no_load_current_a": _float("no_load_current_a"),
        "rated_current_a": _float("rated_current_a"),
        "rated_speed_rpm": _float("rated_speed_rpm"),
        "max_safe_current_a": _float("max_safe_current_a"),
        "max_safe_temp_c": _float("max_safe_temp_c"),
    }


def _load_signal_ids(conn) -> dict[str, int]:
    return {
        row[0]: row[1]
        for row in conn.execute("SELECT canonical_name, signal_id FROM signals")
    }


def _all_run_ids(conn) -> list[str]:
    return [row[0] for row in conn.execute("SELECT run_id FROM runs")]


def _pivot_run(conn, run_id: str, signal_ids: dict[str, int],
               min_quality: int) -> dict[str, dict[str, float]]:
    """
    Return {timestamp_utc: {canonical_name: value}} for a run.
    Only includes samples with quality >= min_quality.
    """
    rows = conn.execute(
        """SELECT s.canonical_name, t.timestamp_utc, t.value
           FROM timeseries_samples t
           JOIN signals s ON s.signal_id = t.signal_id
           WHERE t.run_id = ? AND t.quality >= ?
           ORDER BY t.timestamp_utc""",
        (run_id, min_quality),
    ).fetchall()

    pivoted: dict[str, dict[str, float]] = {}
    for name, ts, val in rows:
        if ts not in pivoted:
            pivoted[ts] = {}
        pivoted[ts][name] = val
    return pivoted


def _derive_for_run(
    conn,
    run_id: str,
    signal_ids: dict[str, int],
    sys_params: dict,
    min_quality: int,
    delta_first: float | None,
) -> dict[str, int]:
    pivoted = _pivot_run(conn, run_id, signal_ids, min_quality)
    timestamps = sorted(pivoted.keys())
    counts: dict[str, int] = {}

    prev: dict[str, float] = {}
    prev_derived: dict[str, float] = {}
    prev_ts: str | None = None
    error_integral = 0.0

    # Trailing window for current_lp15_a / current_ripple_a. Sized in SAMPLES
    # from the configured window in seconds and the grid period, so the filter
    # means the same thing if the acquisition rate ever changes.
    window_s = float(sys_params.get("current_filter_window_s", 15.0))
    grid_dt = float(sys_params.get("default_dt_s", 1.0)) or 1.0
    window_n = max(1, int(round(window_s / grid_dt)))
    current_history: deque = deque(maxlen=window_n)

    for ts in timestamps:
        row = pivoted[ts]
        dt = _timestep_s(prev_ts, ts, sys_params)

        # Push before computing: the window is trailing and INCLUSIVE of the
        # current sample, which is what a causal filter at runtime can see.
        if row.get("current_a") is not None:
            current_history.append(float(row["current_a"]))

        derived, error_integral = _compute_derived_row(
            row=row,
            prev=prev,
            prev_derived=prev_derived,
            dt=dt,
            error_integral=error_integral,
            sys_params=sys_params,
            delta_first=delta_first,
            current_history=current_history,
        )

        for name, (value, formula) in derived.items():
            _insert_derived(conn, run_id, signal_ids, name, ts, value, formula)
            counts[name] = counts.get(name, 0) + 1

        prev = dict(row)
        prev_derived = {k: v for k, (v, _) in derived.items()}
        prev_ts = ts

    return counts


def _compute_derived_row(
    row: dict[str, float],
    prev: dict[str, float],
    prev_derived: dict[str, float],
    dt: float,
    error_integral: float,
    sys_params: dict,
    delta_first: float | None,
    current_history: deque | None = None,
) -> tuple[dict[str, tuple[float, str]], float]:
    """Compute every derived signal for one timestamp.

    Returns ``({name: (value, formula)}, updated_error_integral)``. Signals whose
    inputs (channels or system parameters) are unavailable are simply omitted —
    a missing constant must never silently produce a wrong number.
    """
    out: dict[str, tuple[float, str]] = {}
    fallback = delta_first if delta_first is not None else 0.0

    setpoint = row.get("setpoint_rpm")
    speed = row.get("speed_rpm")
    current = row.get("current_a")
    voltage = row.get("voltage_v")

    max_current = sys_params.get("max_safe_current_a")

    # --- tracking error (commanded operating point vs feedback) ---
    #
    # NOTE the changed semantics. This rig is OPEN LOOP: the command register
    # sets motor voltage and speed follows at 39.27 RPM/V — there is no PID
    # holding a speed target. `setpoint_rpm` is therefore the *measured
    # steady-state operating point* of the commanded register level, and this
    # signal is the deviation from it. It is still the single most useful fault
    # feature (a jam or a slipping belt moves speed away from the level's own
    # nominal), it just is not a servo error. See DECISION_LOG [2026-08-04].
    if setpoint is not None and speed is not None:
        out["tracking_error_rpm"] = (
            setpoint - speed, "setpoint_rpm - speed_rpm"
        )

    # --- first differences ---
    if speed is not None:
        delta = speed - prev["speed_rpm"] if "speed_rpm" in prev else fallback
        out["speed_delta_rpm"] = (delta, "speed_rpm[t]-speed_rpm[t-1]")
        out["accel_rpm_s"] = (delta / dt, "speed_delta_rpm/dt")

    # --- electrical power ---
    # A product is not reachable by the model's linear input layer, so this
    # carries information that voltage and current alone do not.
    if voltage is not None and current is not None:
        out["power_w"] = (voltage * current, "voltage_v*current_a")

    # --- filtered current and current ripple (TRAILING windows) ---
    #
    # Raw current on this rig is acf(1) = 0.205, i.e. mostly measurement noise;
    # the load-carrying component only emerges after filtering (15 s trailing
    # mean -> acf(1) = 0.986). Feeding the raw channel alone would hand the
    # model variance it cannot reduce and raise the reconstruction floor.
    #
    # The ripple (rolling std) separates "noisy current" from "high current" —
    # a distinction the raw channel cannot express, and the signature of
    # commutation or mechanical roughness.
    if current is not None and current_history:
        window = list(current_history)
        mean = sum(window) / len(window)
        out["current_lp15_a"] = (
            mean, f"trailing_mean(current_a, n<={current_history.maxlen})"
        )
        if len(window) >= 2:
            var = sum((v - mean) ** 2 for v in window) / (len(window) - 1)
            ripple = math.sqrt(var)
        else:
            ripple = 0.0
        out["current_ripple_a"] = (
            ripple, f"trailing_std(current_a, n<={current_history.maxlen})"
        )

    # --- speed per volt: the mechanical-health ratio ---
    #
    # The strongest new feature on this rig. Median 39.27 RPM/V with a 4.6%
    # coefficient of variation, and |r| <= 0.17 against every other feature —
    # genuinely independent information. A fall in RPM-per-volt at an unchanged
    # command is precisely what mechanical binding, belt overload or brush wear
    # looks like, and neither speed nor voltage shows it alone.
    if speed is not None and voltage is not None:
        if voltage > _MIN_VOLTAGE_FOR_RATIO_V:
            out["speed_per_volt_rpm_v"] = (
                speed / voltage, "speed_rpm/voltage_v (voltage_v>1)"
            )
        else:
            # De-energised: report 0 rather than a division blow-up. This is a
            # real operating state (4 commanded stops in the source file), not
            # missing data.
            out["speed_per_volt_rpm_v"] = (
                0.0, "0 when voltage_v<=1 (motor de-energised)"
            )

    # --- safety margin (headroom to the configured limit) ---
    if current is not None and max_current is not None:
        out["current_margin_a"] = (
            max_current - current, "max_safe_current_a-current_a"
        )

    return out, error_integral


def _timestep_s(prev_ts: str | None, ts: str, sys_params: dict) -> float:
    """Seconds between consecutive samples, falling back to the configured dt.

    Rate-normalised signals (``accel_rpm_s``, the error integral) are wrong if
    dt is guessed, so it is measured from the timestamps whenever possible.
    """
    default = float(sys_params.get("default_dt_s", 1.0)) or 1.0
    if prev_ts is None:
        return default
    try:
        a = datetime.fromisoformat(prev_ts.replace("Z", "+00:00"))
        b = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return default
    delta = (b - a).total_seconds()
    return delta if delta > 0 else default


def _insert_derived(conn, run_id: str, signal_ids: dict[str, int],
                    canonical_name: str, ts: str, value: float,
                    source_method: str) -> None:
    signal_id = signal_ids.get(canonical_name)
    if signal_id is None:
        return
    conn.execute(
        """INSERT INTO timeseries_samples
           (run_id, signal_id, timestamp_utc, value, quality, source_method)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (run_id, signal_id, ts, value, QUALITY_DERIVED, source_method),
    )


def _write_derivation_report(db_path: str, summary: dict,
                              run_ids: list[str], sys_params: dict) -> None:
    report_path = Path("Phase_1_PC_Training/data/processed/derivation_report.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "db_path": db_path,
        "run_ids": run_ids,
        "system_parameters_used": {
            "Kt": str(sys_params.get("Kt", "[TBD]")),
            "no_load_current_a": str(sys_params.get("no_load_current_a", "[TBD]")),
        },
        "signals_derived": summary.get("signals_derived", {}),
        "runs_processed": summary.get("runs_processed", 0),
    }
    report_path.write_text(json.dumps(report, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compute derived signals and store in IHCS historian"
    )
    parser.add_argument("--db", required=True)
    parser.add_argument("--config",
                        default="Phase_1_PC_Training/configs/project.yaml")
    parser.add_argument("--run-id", default=None,
                        help="Specific run_id to process (default: all runs)")
    args = parser.parse_args()

    summary = derive_signals(
        db_path=args.db,
        config_path=args.config,
        run_id=args.run_id,
    )
    print(f"Derived signals: {summary}")


if __name__ == "__main__":
    main()
