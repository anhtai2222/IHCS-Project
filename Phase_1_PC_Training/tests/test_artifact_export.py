"""Tests for Phase_1_PC_Training/export/package_for_raspi.py

As of 2026-05-17 (M3) the artifact contains ``mpc/`` and ``lstm_anomaly/``
only. The deprecated ``ppo_setpoint/`` and ``lstm_dynamics/`` directories are
no longer produced — see DECISION_LOG.md [2026-05-17].
"""

import hashlib
import json
import tarfile
from pathlib import Path

import numpy as np
import pytest
import yaml


def _write_dummy_plant_model(path: Path) -> None:
    """Write a minimal valid plant_model_ss.npz so packaging finds it."""
    A = np.eye(3, dtype=np.float64) * 0.9
    B = np.array([[0.1], [0.0], [0.0]], dtype=np.float64)
    C = np.array([[1.0, 0.0, 0.0]], dtype=np.float64)
    D = np.zeros((1, 1), dtype=np.float64)
    x_eq = np.array([1500.0, 0.5, 25.0], dtype=np.float64)
    u_eq = np.array([1500.0], dtype=np.float64)
    meta = json.dumps({
        "state_names": ["speed_rpm", "current_a", "temp_c"],
        "input_names": ["setpoint_rpm"],
        "output_names": ["speed_rpm"],
    })
    np.savez(
        path, A=A, B=B, C=C, D=D, dt=np.array(0.1),
        x_eq=x_eq, u_eq=u_eq,
        identification_metadata=np.array(meta),
    )


@pytest.fixture()
def minimal_tree(tmp_path):
    """Build a minimal directory tree that mirrors the real project structure.

    Includes the MPC inputs that ``package_for_raspi`` now bundles:
      * ``Phase_1_PC_Training/models/plant_model_ss.npz`` (from M1)
      * ``Phase_1_PC_Training/models/lstm_anomaly/*`` (from LSTM anomaly training)
    """
    root = tmp_path

    cfg_dir = root / "Phase_1_PC_Training" / "configs"
    cfg_dir.mkdir(parents=True)

    export_cfg = {
        "artifact": {"name": "ihcs_raspi_policy", "version": "0.1.0",
                      "target_device": "raspberry_pi"},
        "paths": {
            "lstm_anomaly_dir": "Phase_1_PC_Training/models/lstm_anomaly",
            "mpc_dir": "Phase_1_PC_Training/models",
            "processed_dir": "Phase_1_PC_Training/data/processed",
            "system_parameters": "Phase_1_PC_Training/configs/system_parameters.yaml",
            "signal_registry": "Phase_1_PC_Training/configs/signal_registry.yaml",
            "artifacts_dir": "Phase_1_PC_Training/artifacts",
            "releases_dir": "Phase_1_PC_Training/artifacts/releases",
        },
        "safety": {
            "mode": "advisory_only",
            "control_role": "mpc_recommends_pid_setpoint",
            "human_approval_required": True,
            "plc_write_allowed": False,
        },
    }
    with open(cfg_dir / "export_raspi.yaml", "w") as f:
        yaml.dump(export_cfg, f)

    with open(cfg_dir / "system_parameters.yaml", "w") as f:
        yaml.dump({"Kt": "[TBD]", "rated_rpm": 3000}, f)

    with open(cfg_dir / "signal_registry.yaml", "w") as f:
        yaml.dump({"signals": [{"canonical_name": "speed_rpm", "unit": "rpm"}]}, f)

    with open(cfg_dir / "dataset.yaml", "w") as f:
        yaml.dump({
            "features": ["speed_rpm", "current_a", "temp_c"],
            "window_size": 50, "stride": 1, "scaler": "standard"
        }, f)

    # processed data
    proc_dir = root / "Phase_1_PC_Training" / "data" / "processed"
    proc_dir.mkdir(parents=True)
    (proc_dir / "scaler.json").write_text(json.dumps({"method": "standard"}))
    (proc_dir / "feature_list.json").write_text(json.dumps(["speed_rpm", "current_a"]))

    # lstm_anomaly model dir
    ano_dir = root / "Phase_1_PC_Training" / "models" / "lstm_anomaly"
    ano_dir.mkdir(parents=True)
    (ano_dir / "model.onnx").write_bytes(b"ONNX_DUMMY")
    (ano_dir / "thresholds.json").write_text(json.dumps({"warning_threshold": 0.5}))
    (ano_dir / "metrics.json").write_text(json.dumps({"smoke": True}))
    (ano_dir / "window_config.json").write_text(json.dumps({"window_size": 50}))

    # mpc plant model produced by M1
    models_dir = root / "Phase_1_PC_Training" / "models"
    _write_dummy_plant_model(models_dir / "plant_model_ss.npz")

    # artifacts dirs
    (root / "Phase_1_PC_Training" / "artifacts" / "releases").mkdir(parents=True)

    return root, cfg_dir / "export_raspi.yaml"


def _run_package(minimal_tree):
    from Phase_1_PC_Training.export.package_for_raspi import package_for_raspi
    root, cfg_path = minimal_tree
    return package_for_raspi(str(cfg_path), root_dir=str(root))


# --- structure tests ---

def test_artifact_dir_created(minimal_tree):
    result = _run_package(minimal_tree)
    assert Path(result["artifact_dir"]).is_dir()


def test_release_tar_created(minimal_tree):
    result = _run_package(minimal_tree)
    assert Path(result["release_path"]).exists()
    assert result["release_path"].endswith(".tar.gz")


def test_manifest_json_present(minimal_tree):
    result = _run_package(minimal_tree)
    manifest_path = Path(result["artifact_dir"]) / "manifest.json"
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text())
    assert manifest["artifact_name"] == "ihcs_raspi_policy"
    assert manifest["artifact_version"] == "0.1.0"


def test_checksums_file_present(minimal_tree):
    result = _run_package(minimal_tree)
    chk_path = Path(result["artifact_dir"]) / "checksums.sha256"
    assert chk_path.exists()
    lines = chk_path.read_text().strip().splitlines()
    assert len(lines) > 0


def test_model_card_present(minimal_tree):
    result = _run_package(minimal_tree)
    mc_path = Path(result["artifact_dir"]) / "model_card.md"
    assert mc_path.exists()
    content = mc_path.read_text()
    assert "advisory_only" in content
    assert "plc write" in content.lower()


# --- safety invariants ---

def test_manifest_safety_fields(minimal_tree):
    result = _run_package(minimal_tree)
    m = result["manifest"]
    assert m["safety_mode"] == "advisory_only"
    assert m["human_approval_required"] is True
    assert m["plc_write_allowed"] is False
    assert m["outputs"]["autonomous_action"] is False
    assert m["outputs"]["plc_write_performed"] is False


def test_manifest_mpc_output_is_delta_setpoint(minimal_tree):
    """Manifest's outputs.mpc_output is the canonical advisory action."""
    result = _run_package(minimal_tree)
    m = result["manifest"]
    assert m["outputs"]["mpc_output"] == "recommended_delta_setpoint_rpm"
    # The deprecated ppo_output key must be absent.
    assert "ppo_output" not in m["outputs"]


def test_manifest_control_role_is_mpc(minimal_tree):
    result = _run_package(minimal_tree)
    m = result["manifest"]
    assert m["control_role"] == "mpc_recommends_pid_setpoint"


def test_manifest_models_block_uses_mpc_setpoint(minimal_tree):
    result = _run_package(minimal_tree)
    models = result["manifest"]["models"]
    assert "mpc_setpoint" in models
    assert "ppo_setpoint" not in models
    assert "lstm_dynamics" not in models
    mpc = models["mpc_setpoint"]
    for key in ("plant_model", "cost_weights", "constraints",
                "horizon_config", "safety_envelope"):
        assert key in mpc, f"manifest.models.mpc_setpoint missing key: {key}"


# --- checksum integrity ---

def test_checksums_are_valid_sha256(minimal_tree):
    result = _run_package(minimal_tree)
    artifact_dir = Path(result["artifact_dir"])
    chk_path = artifact_dir / "checksums.sha256"
    for line in chk_path.read_text().strip().splitlines():
        parts = line.split("  ", 1)
        assert len(parts) == 2
        expected_hex, rel_path = parts
        file_path = artifact_dir / rel_path
        assert file_path.exists(), f"Checksummed file missing: {rel_path}"
        actual = hashlib.sha256(file_path.read_bytes()).hexdigest()
        assert actual == expected_hex, f"Checksum mismatch: {rel_path}"


def test_checksums_dict_matches_file(minimal_tree):
    result = _run_package(minimal_tree)
    artifact_dir = Path(result["artifact_dir"])
    chk_path = artifact_dir / "checksums.sha256"
    file_checksums = {}
    for line in chk_path.read_text().strip().splitlines():
        hex_val, rel = line.split("  ", 1)
        file_checksums[rel] = hex_val
    assert "manifest.json" in file_checksums
    assert "checksums.sha256" not in file_checksums


# --- tar content ---

def test_tar_contains_manifest(minimal_tree):
    result = _run_package(minimal_tree)
    with tarfile.open(result["release_path"], "r:gz") as tar:
        names = tar.getnames()
    assert any("manifest.json" in n for n in names)


def test_tar_contains_all_model_files(minimal_tree):
    """The MPC layout requires lstm_anomaly + the five mpc/ files."""
    result = _run_package(minimal_tree)
    with tarfile.open(result["release_path"], "r:gz") as tar:
        names = set(tar.getnames())
    slug = result["artifact_slug"]
    expected = {
        f"{slug}/lstm_anomaly/model.onnx",
        f"{slug}/mpc/plant_model.npz",
        f"{slug}/mpc/cost_weights.json",
        f"{slug}/mpc/constraints.json",
        f"{slug}/mpc/horizon_config.json",
        f"{slug}/mpc/safety_envelope.json",
    }
    missing = expected - names
    assert not missing, f"missing from tar: {missing}"


def test_tar_does_not_contain_archived_layout(minimal_tree):
    """Archived directories must never appear in the deployment tarball."""
    result = _run_package(minimal_tree)
    with tarfile.open(result["release_path"], "r:gz") as tar:
        names = tar.getnames()
    assert not any("ppo_setpoint/" in n for n in names)
    assert not any("lstm_dynamics/" in n for n in names)


def test_tar_does_not_contain_raw_csv(minimal_tree):
    result = _run_package(minimal_tree)
    with tarfile.open(result["release_path"], "r:gz") as tar:
        names = tar.getnames()
    assert not any(n.endswith(".csv") for n in names)


def test_tar_does_not_contain_npz_windows(minimal_tree):
    result = _run_package(minimal_tree)
    with tarfile.open(result["release_path"], "r:gz") as tar:
        names = tar.getnames()
    assert not any("_windows.npz" in n for n in names)


# --- missing files handled gracefully ---

def test_missing_models_listed_not_crashed(tmp_path):
    """Export succeeds even when ONNX models / plant_model haven't been produced yet."""
    from Phase_1_PC_Training.export.package_for_raspi import package_for_raspi

    cfg_dir = tmp_path / "Phase_1_PC_Training" / "configs"
    cfg_dir.mkdir(parents=True)
    (tmp_path / "Phase_1_PC_Training" / "artifacts" / "releases").mkdir(parents=True)
    (tmp_path / "Phase_1_PC_Training" / "data" / "processed").mkdir(parents=True)

    cfg = {
        "artifact": {"name": "ihcs_raspi_policy", "version": "0.1.0",
                      "target_device": "raspberry_pi"},
        "paths": {
            "lstm_anomaly_dir": "Phase_1_PC_Training/models/lstm_anomaly",
            "mpc_dir": "Phase_1_PC_Training/models",
            "processed_dir": "Phase_1_PC_Training/data/processed",
            "system_parameters": "Phase_1_PC_Training/configs/system_parameters.yaml",
            "signal_registry": "Phase_1_PC_Training/configs/signal_registry.yaml",
            "artifacts_dir": "Phase_1_PC_Training/artifacts",
            "releases_dir": "Phase_1_PC_Training/artifacts/releases",
        },
        "safety": {"mode": "advisory_only", "control_role": "mpc_recommends_pid_setpoint",
                   "human_approval_required": True, "plc_write_allowed": False},
    }
    with open(cfg_dir / "export_raspi.yaml", "w") as f:
        yaml.dump(cfg, f)

    result = package_for_raspi(str(cfg_dir / "export_raspi.yaml"), root_dir=str(tmp_path))
    # Should not crash; missing files reported.
    assert "missing_files" in result
    assert len(result["missing_files"]) > 0
    # Release still created.
    assert Path(result["release_path"]).exists()


# --- preprocessing files included ---

def test_preprocessing_signal_registry_json(minimal_tree):
    result = _run_package(minimal_tree)
    sr = Path(result["artifact_dir"]) / "preprocessing" / "signal_registry.json"
    assert sr.exists()
    data = json.loads(sr.read_text())
    assert "signals" in data


def test_preprocessing_system_parameters_json(minimal_tree):
    result = _run_package(minimal_tree)
    sp = Path(result["artifact_dir"]) / "preprocessing" / "system_parameters.json"
    assert sp.exists()
