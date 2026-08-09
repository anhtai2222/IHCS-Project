"""Tests for Phase 2 advisory runtime (artifact_loader, safety_envelope, inference_engine).

As of 2026-05-17 the artifact fixtures use the MPC layout (``mpc/`` directory)
instead of the deprecated ``ppo_setpoint/`` and ``lstm_dynamics/`` layout.
"""

import hashlib
import json
import sys
import tarfile
import tempfile
from pathlib import Path

import numpy as np
import pytest
import yaml


# ---------------------------------------------------------------------------
# Helpers to build a minimal valid artifact directory
# ---------------------------------------------------------------------------

def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_checksums(artifact_dir: Path) -> None:
    checksum_path = artifact_dir / "checksums.sha256"
    lines = []
    for path in sorted(artifact_dir.rglob("*")):
        if path.is_file() and path.name != "checksums.sha256":
            rel = path.relative_to(artifact_dir)
            lines.append(f"{_sha256(path)}  {rel}\n")
    checksum_path.write_text("".join(lines))


def _write_minimal_plant_model(path: Path) -> None:
    """Write a stable 3-state plant model.npz suitable for MPC tests.

    Uses simple decoupled dynamics so the QP is well-conditioned even without
    running the M1 identification routine inside every test.
    """
    A = np.array([[0.7, 0.0, 0.0],
                  [0.0, 0.6, 0.0],
                  [0.0, 0.0, 0.99]], dtype=np.float64)
    B = np.array([[0.3], [0.05], [0.0]], dtype=np.float64)
    C = np.array([[1.0, 0.0, 0.0]], dtype=np.float64)
    D = np.zeros((1, 1), dtype=np.float64)
    x_eq = np.array([1500.0, 0.5, 25.0], dtype=np.float64)
    u_eq = np.array([1500.0], dtype=np.float64)
    meta = json.dumps({
        "state_names": ["speed_rpm", "current_a", "temp_c"],
        "input_names": ["setpoint_rpm"],
        "output_names": ["speed_rpm"],
        "r2_below_threshold": False,
    })
    np.savez(
        path, A=A, B=B, C=C, D=D, dt=np.array(0.1),
        x_eq=x_eq, u_eq=u_eq,
        identification_metadata=np.array(meta),
    )


def _make_artifact(tmp_path: Path, plc_write_allowed: bool = False,
                   safety_mode: str = "advisory_only",
                   human_approval_required: bool = True) -> Path:
    """Build a minimal valid (MPC-layout) artifact directory in tmp_path."""
    ad = tmp_path / "ihcs_raspi_policy_0.1.0"
    for sub in ("preprocessing", "lstm_anomaly", "mpc"):
        (ad / sub).mkdir(parents=True)

    manifest = {
        "artifact_name": "ihcs_raspi_policy",
        "artifact_version": "0.1.0",
        "target_device": "raspberry_pi",
        "created_at_utc": "2026-01-01T00:00:00+00:00",
        "source_historian": "Phase_1_PC_Training/data/historian/ihcs.sqlite",
        "safety_mode": safety_mode,
        "control_role": "mpc_recommends_pid_setpoint",
        "human_approval_required": human_approval_required,
        "plc_write_allowed": plc_write_allowed,
        "models": {
            "lstm_anomaly": {
                "path": "lstm_anomaly/model.onnx",
                "purpose": "anomaly_detection",
                "thresholds": "lstm_anomaly/thresholds.json",
            },
            "mpc_setpoint": {
                "plant_model": "mpc/plant_model.npz",
                "cost_weights": "mpc/cost_weights.json",
                "constraints": "mpc/constraints.json",
                "horizon_config": "mpc/horizon_config.json",
                "safety_envelope": "mpc/safety_envelope.json",
                "purpose": "command_setpoint_recommendation",
            },
        },
        "preprocessing": {
            "scaler": "preprocessing/scaler.json",
            "feature_list": "preprocessing/feature_list.json",
        },
        "outputs": {
            "mpc_output": "recommended_delta_setpoint_rpm",
            "autonomous_action": False,
            "plc_write_performed": False,
        },
    }
    (ad / "manifest.json").write_text(json.dumps(manifest, indent=2))

    # preprocessing
    features = ["speed_rpm", "current_a", "temp_c", "tracking_error_rpm",
                "setpoint_rpm", "voltage_v", "load_torque_est_nm", "pid_output_percent"]
    (ad / "preprocessing" / "feature_list.json").write_text(json.dumps(features))
    scaler = {"method": "standard",
              "mean": [0.0] * len(features),
              "scale": [1.0] * len(features)}
    (ad / "preprocessing" / "scaler.json").write_text(json.dumps(scaler))
    (ad / "preprocessing" / "signal_registry.json").write_text(json.dumps({"signals": []}))
    # motor.rpm_per_volt is REQUIRED since 2026-08-05: the MPC's manipulated
    # variable is voltage, and the engine converts it to the RPM the advisory
    # contract publishes. A fixture without it must fail loudly, not default.
    (ad / "preprocessing" / "system_parameters.json").write_text(json.dumps({
        "motor": {"rpm_per_volt": 39.2742, "Kt": "[TBD]"},
    }))
    obs_cfg = {"features": features, "window_size": 50, "stride": 1}
    (ad / "preprocessing" / "observation_config.json").write_text(json.dumps(obs_cfg))

    # lstm_anomaly
    (ad / "lstm_anomaly" / "model.onnx").write_bytes(b"ONNX")
    (ad / "lstm_anomaly" / "thresholds.json").write_text(json.dumps({
        "warning_threshold": 0.5, "critical_threshold": 2.0
    }))
    (ad / "lstm_anomaly" / "metrics.json").write_text(json.dumps({"smoke": True}))
    (ad / "lstm_anomaly" / "window_config.json").write_text(json.dumps({"window_size": 50}))

    # mpc
    _write_minimal_plant_model(ad / "mpc" / "plant_model.npz")
    (ad / "mpc" / "cost_weights.json").write_text(json.dumps({
        "Q": [[1.0]], "R": [[0.1]],
        "rho_I": 1000.0, "rho_T": 1000.0,
    }))
    (ad / "mpc" / "constraints.json").write_text(json.dumps({
        "u_min": 0.0, "u_max": 3000.0,
        "du_min": -200.0, "du_max": 200.0,
        "I_max": 10.0, "T_max": 80.0,
    }))
    (ad / "mpc" / "horizon_config.json").write_text(json.dumps({"N": 10, "dt": 0.1}))
    (ad / "mpc" / "safety_envelope.json").write_text(json.dumps({
        "mode": "advisory_only",
        "action_bounds": {"min_delta_setpoint_rpm": -200.0, "max_delta_setpoint_rpm": 200.0},
        "setpoint_bounds": {"min_setpoint_rpm": 0.0, "max_setpoint_rpm": 3000.0},
    }))

    (ad / "model_card.md").write_text("# Model Card\nadvisory_only\nplc_write_allowed: false\n")

    _write_checksums(ad)
    return ad


# ---------------------------------------------------------------------------
# ArtifactLoader tests
# ---------------------------------------------------------------------------

def test_artifact_loads_successfully(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.artifact_loader import ArtifactLoader
    ad = _make_artifact(tmp_path)
    loader = ArtifactLoader(str(ad))
    manifest = loader.load_and_verify()
    assert manifest["artifact_name"] == "ihcs_raspi_policy"


def test_artifact_loader_verifies_safety_mode(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.artifact_loader import (
        ArtifactIntegrityError, ArtifactLoader,
    )
    ad = _make_artifact(tmp_path, safety_mode="production_control")
    loader = ArtifactLoader(str(ad))
    with pytest.raises(ArtifactIntegrityError, match="advisory_only"):
        loader.load_and_verify()


def test_artifact_loader_rejects_plc_write_true(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.artifact_loader import (
        ArtifactIntegrityError, ArtifactLoader,
    )
    ad = _make_artifact(tmp_path, plc_write_allowed=True)
    loader = ArtifactLoader(str(ad))
    with pytest.raises(ArtifactIntegrityError, match="plc_write_allowed"):
        loader.load_and_verify()


def test_artifact_loader_rejects_missing_checksums(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.artifact_loader import (
        ArtifactIntegrityError, ArtifactLoader,
    )
    ad = _make_artifact(tmp_path)
    (ad / "checksums.sha256").unlink()
    loader = ArtifactLoader(str(ad))
    with pytest.raises(ArtifactIntegrityError, match="checksums.sha256"):
        loader.load_and_verify()


def test_artifact_loader_rejects_tampered_file(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.artifact_loader import (
        ArtifactIntegrityError, ArtifactLoader,
    )
    ad = _make_artifact(tmp_path)
    # Tamper with a file after checksums were written
    (ad / "preprocessing" / "feature_list.json").write_text(json.dumps(["tampered"]))
    loader = ArtifactLoader(str(ad))
    with pytest.raises(ArtifactIntegrityError, match="CHECKSUM_MISMATCH"):
        loader.load_and_verify()


def test_artifact_loader_fails_missing_manifest(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.artifact_loader import (
        ArtifactIntegrityError, ArtifactLoader,
    )
    loader = ArtifactLoader(str(tmp_path / "nonexistent"))
    with pytest.raises(ArtifactIntegrityError, match="manifest.json"):
        loader.load_and_verify()


# ---------------------------------------------------------------------------
# SafetyEnvelope tests
# ---------------------------------------------------------------------------

def test_safety_envelope_pass(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.safety_envelope import SafetyEnvelope
    cfg = {
        "mode": "advisory_only",
        "action_bounds": {"min_delta_setpoint_rpm": -200.0, "max_delta_setpoint_rpm": 200.0},
        "setpoint_bounds": {"min_setpoint_rpm": 0.0, "max_setpoint_rpm": 3000.0},
    }
    env = SafetyEnvelope(cfg)
    result = env.apply(raw_delta=50.0, current_setpoint=1500.0)
    assert result["state"] == "pass"
    assert result["delta_setpoint_rpm"] == 50.0
    assert result["recommended_setpoint_rpm"] == 1550.0


def test_safety_envelope_clips_delta(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.safety_envelope import SafetyEnvelope
    cfg = {
        "action_bounds": {"min_delta_setpoint_rpm": -200.0, "max_delta_setpoint_rpm": 200.0},
        "setpoint_bounds": {"min_setpoint_rpm": 0.0, "max_setpoint_rpm": 3000.0},
    }
    env = SafetyEnvelope(cfg)
    result = env.apply(raw_delta=500.0, current_setpoint=1500.0)
    assert result["state"] == "clipped"
    assert result["delta_setpoint_rpm"] == 200.0


def test_safety_envelope_blocks_on_critical_anomaly():
    from Phase_2_RaspberryPi_Deployment.runtime.safety_envelope import SafetyEnvelope
    cfg = {"action_bounds": {"min_delta_setpoint_rpm": -200.0, "max_delta_setpoint_rpm": 200.0}}
    thresholds = {"warning_threshold": 0.5, "critical_threshold": 2.0}
    env = SafetyEnvelope(cfg, thresholds)
    result = env.apply(raw_delta=50.0, current_setpoint=1500.0, anomaly_score=3.0)
    assert result["state"] == "blocked"
    assert result["delta_setpoint_rpm"] is None
    assert "anomaly_score" in result["block_reason"]


def test_safety_envelope_pass_below_critical():
    from Phase_2_RaspberryPi_Deployment.runtime.safety_envelope import SafetyEnvelope
    cfg = {"action_bounds": {"min_delta_setpoint_rpm": -200.0, "max_delta_setpoint_rpm": 200.0}}
    thresholds = {"warning_threshold": 0.5, "critical_threshold": 2.0}
    env = SafetyEnvelope(cfg, thresholds)
    result = env.apply(raw_delta=50.0, current_setpoint=1500.0, anomaly_score=1.0)
    assert result["state"] == "pass"


# ---------------------------------------------------------------------------
# InferenceEngine safety invariant tests
# ---------------------------------------------------------------------------

def _make_loader(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.artifact_loader import ArtifactLoader
    ad = _make_artifact(tmp_path)
    loader = ArtifactLoader(str(ad))
    loader.load_and_verify()
    return loader


OBS = {
    "setpoint_rpm": 1500.0,
    "speed_rpm": 1488.0,
    "tracking_error_rpm": 12.0,
    "current_a": 2.4,
    "temp_c": 43.2,
    "voltage_v": 48.1,
    "load_torque_est_nm": 0.7,
    "pid_output_percent": 62.0,
}


def test_advisory_mode_is_advisory_only(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.inference_engine import InferenceEngine
    loader = _make_loader(tmp_path)
    engine = InferenceEngine(loader)
    engine.load()
    advisory = engine.run_advisory(OBS)
    assert advisory["mode"] == "advisory_only"


def test_advisory_human_approval_required(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.inference_engine import InferenceEngine
    loader = _make_loader(tmp_path)
    engine = InferenceEngine(loader)
    engine.load()
    advisory = engine.run_advisory(OBS)
    assert advisory["safety"]["human_approval_required"] is True


def test_advisory_no_autonomous_action(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.inference_engine import InferenceEngine
    loader = _make_loader(tmp_path)
    engine = InferenceEngine(loader)
    engine.load()
    advisory = engine.run_advisory(OBS)
    assert advisory["safety"]["autonomous_action"] is False


def test_advisory_plc_write_not_allowed(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.inference_engine import InferenceEngine
    loader = _make_loader(tmp_path)
    engine = InferenceEngine(loader)
    engine.load()
    advisory = engine.run_advisory(OBS)
    assert advisory["safety"]["plc_write_allowed"] is False
    assert advisory["safety"]["plc_write_performed"] is False


def test_advisory_operator_action_required(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.inference_engine import InferenceEngine
    loader = _make_loader(tmp_path)
    engine = InferenceEngine(loader)
    engine.load()
    advisory = engine.run_advisory(OBS)
    assert advisory["operator_action_required"] is True


def test_advisory_recommendation_type(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.inference_engine import InferenceEngine
    loader = _make_loader(tmp_path)
    engine = InferenceEngine(loader)
    engine.load()
    advisory = engine.run_advisory(OBS)
    rec = advisory["recommendation"]
    assert rec["type"] == "command_setpoint_recommendation"


def test_advisory_has_required_fields(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.inference_engine import InferenceEngine
    loader = _make_loader(tmp_path)
    engine = InferenceEngine(loader)
    engine.load()
    advisory = engine.run_advisory(OBS)
    for field in ("timestamp_utc", "mode", "system_id", "current_state",
                  "recommendation", "model_evidence", "safety", "operator_action_required"):
        assert field in advisory, f"Missing field: {field}"


def test_advisory_system_id(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.inference_engine import InferenceEngine
    loader = _make_loader(tmp_path)
    engine = InferenceEngine(loader)
    engine.load()
    advisory = engine.run_advisory(OBS)
    assert advisory["system_id"] == "ihcs_servo_conveyor"


def test_inference_accepts_dataset_metadata_scaler_keys(tmp_path):
    """Runtime accepts metadata produced by the Phase 1 dataset builder."""
    from Phase_2_RaspberryPi_Deployment.runtime.artifact_loader import ArtifactLoader
    from Phase_2_RaspberryPi_Deployment.runtime.inference_engine import InferenceEngine

    ad = _make_artifact(tmp_path)
    features = ["setpoint_rpm", "speed_rpm", "current_a"]
    (ad / "preprocessing" / "feature_list.json").write_text(json.dumps({
        "features": features,
        "created_at_utc": "2026-01-01T00:00:00+00:00",
    }))
    (ad / "preprocessing" / "scaler.json").write_text(json.dumps({
        "method": "standard",
        "mean_": [1000.0, 900.0, 2.0],
        "scale_": [100.0, 50.0, 0.5],
    }))
    _write_checksums(ad)

    loader = ArtifactLoader(str(ad))
    loader.load_and_verify()
    engine = InferenceEngine(loader)
    engine.load()

    scaled = engine._build_feature_vector({
        "setpoint_rpm": 1200.0,
        "speed_rpm": 950.0,
        "current_a": 3.0,
    })
    np.testing.assert_allclose(scaled, np.array([2.0, 1.0, 2.0], dtype=np.float32))


def test_advisory_no_plc_write_performed(tmp_path):
    from Phase_2_RaspberryPi_Deployment.runtime.inference_engine import InferenceEngine
    loader = _make_loader(tmp_path)
    engine = InferenceEngine(loader)
    engine.load()
    for _ in range(5):
        advisory = engine.run_advisory(OBS)
        assert advisory["safety"]["plc_write_performed"] is False


def test_verify_no_plc_writes_script_passes():
    """Static check: no PLC write violations in Phase 2 runtime source."""
    from Phase_2_RaspberryPi_Deployment.scripts.verify_no_plc_writes import scan
    root = Path(__file__).resolve().parents[1] / "runtime"
    violations = scan(str(root))
    assert violations == [], f"PLC write violations: {violations}"
