"""Package trained artifacts into a versioned Raspberry Pi deployment bundle.

Creates ``ihcs_raspi_policy_<version>/`` with all files required by
``shared/contracts/artifact_contract.md`` and ``shared/contracts/mpc_contract.md``,
generates ``manifest.json`` + ``checksums.sha256``, then creates a tar.gz release.

Excludes: raw CSV, full SQLite, training .npz windows, training scripts.

As of 2026-05-17 the artifact contains ``mpc/`` (Linear MPC config) and
``lstm_anomaly/``. The deprecated ``ppo_setpoint/`` and ``lstm_dynamics/``
directories are no longer produced — see DECISION_LOG.md [2026-05-17].
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tarfile
from datetime import datetime, timezone
from pathlib import Path

import yaml


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _copy_if_exists(src: Path, dst: Path) -> bool:
    if src.exists():
        shutil.copy2(src, dst)
        return True
    return False


def _yaml_to_json_file(src: Path, dst: Path) -> bool:
    if not src.exists():
        return False
    with open(src) as f:
        data = yaml.safe_load(f)
    with open(dst, "w") as f:
        json.dump(data, f, indent=2)
    return True


def _write_model_card(artifact_dir: Path, config: dict) -> None:
    art = config.get("artifact", {})
    name = art.get("name", "ihcs_raspi_policy")
    version = art.get("version", "0.1.0")
    safety = config.get("safety", {})

    content = f"""# Model Card: {name} v{version}

## Overview
IHCS Raspberry Pi advisory policy package.
Target device: {art.get("target_device", "raspberry_pi")}

## Safety
- Mode: {safety.get("mode", "advisory_only")}
- Control role: {safety.get("control_role", "mpc_recommends_pid_setpoint")}
- Human approval required: {safety.get("human_approval_required", True)}
- PLC write allowed: {safety.get("plc_write_allowed", False)}

## Models
| Component | Purpose |
|-----------|---------|
| mpc/plant_model.npz | Discrete LTI state-space model (A, B, C, D, x_eq, u_eq) |
| mpc/cost_weights.json | Q, R, ρ_I, ρ_T |
| mpc/constraints.json | u_min, u_max, du_min, du_max, I_max, T_max |
| mpc/horizon_config.json | Prediction horizon N, dt |
| mpc/safety_envelope.json | Runtime clipping/blocking envelope (defense-in-depth) |
| lstm_anomaly/model.onnx | Anomaly detection (reconstruction) |

## MPC Output
The MPC outputs **recommended_delta_setpoint_rpm** only.
It does NOT output PWM, voltage, current, torque, or any PLC register value.
All outputs require human approval before application.

## Intended Use
Phase 2 advisory-only runtime on Raspberry Pi. Operator reviews recommendations.
No autonomous PLC writes are performed.

## Out of Scope
- Direct motor control
- Autonomous PLC register modification
- Real-time closed-loop control without human oversight
"""
    (artifact_dir / "model_card.md").write_text(content)


def _build_manifest(config: dict, created_at: str) -> dict:
    art = config.get("artifact", {})
    safety = config.get("safety", {})

    manifest = {
        "artifact_name": art.get("name", "ihcs_raspi_policy"),
        "artifact_version": art.get("version", "0.1.0"),
        "target_device": art.get("target_device", "raspberry_pi"),
        "created_at_utc": created_at,
        "source_historian": "Phase_1_PC_Training/data/historian/ihcs.sqlite",
        "safety_mode": safety.get("mode", "advisory_only"),
        "control_role": safety.get("control_role", "mpc_recommends_pid_setpoint"),
        "human_approval_required": safety.get("human_approval_required", True),
        "plc_write_allowed": safety.get("plc_write_allowed", False),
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
            "observation_config": "preprocessing/observation_config.json",
            "signal_registry": "preprocessing/signal_registry.json",
            "system_parameters": "preprocessing/system_parameters.json",
        },
        "outputs": {
            "mpc_output": "recommended_delta_setpoint_rpm",
            "recommended_setpoint": "setpoint_rpm",
            "autonomous_action": False,
            "plc_write_performed": False,
        },
    }
    return manifest


def _write_checksums(artifact_dir: Path) -> dict:
    checksums = {}
    checksum_path = artifact_dir / "checksums.sha256"

    for path in sorted(artifact_dir.rglob("*")):
        if path.is_file() and path.name != "checksums.sha256":
            rel = path.relative_to(artifact_dir)
            checksums[str(rel)] = _sha256(path)

    lines = [f"{v}  {k}\n" for k, v in sorted(checksums.items())]
    checksum_path.write_text("".join(lines))
    return checksums


def _register_artifact(db_path: Path, artifact_name: str, version: str,
                        release_path: Path, manifest: dict, checksums: dict) -> None:
    try:
        import sqlite3
        if not db_path.exists():
            return
        with sqlite3.connect(str(db_path)) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO artifact_registry
                    (artifact_name, artifact_version, created_at_utc, release_path,
                     manifest_json, checksum_sha256, safety_mode, plc_write_allowed)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                artifact_name,
                version,
                manifest["created_at_utc"],
                str(release_path),
                json.dumps(manifest),
                json.dumps(checksums),
                manifest["safety_mode"],
                int(manifest["plc_write_allowed"]),
            ))
    except Exception:
        pass  # registry update is best-effort; export still succeeds


# Default MPC config values applied when the corresponding config file is
# missing from the source layout. These match ``shared/contracts/mpc_contract.md``
# defaults and the simulator's defaults — operators are expected to tune them
# once real data is available.
_DEFAULT_COST_WEIGHTS = {
    "Q": [[1.0]],
    "R": [[0.1]],
    "rho_I": 1000.0,
    "rho_T": 1000.0,
}
_DEFAULT_CONSTRAINTS = {
    "u_min": 0.0,
    "u_max": 3000.0,
    "du_min": -200.0,
    "du_max": 200.0,
    "I_max": 10.0,
    "T_max": 80.0,
}
_DEFAULT_HORIZON = {"N": 20, "dt": 0.1}
_DEFAULT_SAFETY_ENVELOPE = {
    "mode": "advisory_only",
    "action_bounds": {"min_delta_setpoint_rpm": -200.0, "max_delta_setpoint_rpm": 200.0},
    "setpoint_bounds": {"min_setpoint_rpm": 0.0, "max_setpoint_rpm": 3000.0},
}


def _bundle_mpc(mpc_src_dir: Path, mpc_dst: Path) -> list[str]:
    """Copy or synthesise the five files under ``mpc/``.

    Returns a list of missing-file warnings.
    """
    missing: list[str] = []

    # plant_model.npz — produced by M1 (identify_plant). Required.
    if not _copy_if_exists(mpc_src_dir / "plant_model_ss.npz", mpc_dst / "plant_model.npz"):
        # Try the legacy "plant_model.npz" name as a fallback
        if not _copy_if_exists(mpc_src_dir / "plant_model.npz", mpc_dst / "plant_model.npz"):
            missing.append("mpc/plant_model.npz (run identify_plant first)")

    # Config JSONs — copy if present, otherwise write defaults
    for name, default in (
        ("cost_weights.json", _DEFAULT_COST_WEIGHTS),
        ("constraints.json", _DEFAULT_CONSTRAINTS),
        ("horizon_config.json", _DEFAULT_HORIZON),
        ("safety_envelope.json", _DEFAULT_SAFETY_ENVELOPE),
    ):
        if not _copy_if_exists(mpc_src_dir / name, mpc_dst / name):
            (mpc_dst / name).write_text(json.dumps(default, indent=2))
    return missing


def package_for_raspi(config_path: str, root_dir: str = ".") -> dict:
    """Build the versioned Raspberry Pi artifact package.

    Returns dict with keys: artifact_dir, release_path, manifest, checksums,
    missing_files (list of files not found — exported anyway with warning).
    """
    root = Path(root_dir).resolve()
    cfg_path = Path(config_path)
    if not cfg_path.is_absolute():
        cfg_path = root / cfg_path

    with open(cfg_path) as f:
        config = yaml.safe_load(f)

    art = config.get("artifact", {})
    paths_cfg = config.get("paths", {})
    name = art.get("name", "ihcs_raspi_policy")
    version = art.get("version", "0.1.0")
    artifact_slug = f"{name}_{version}"

    def p(key: str) -> Path:
        val = paths_cfg.get(key, "")
        path = Path(val)
        return path if path.is_absolute() else root / path

    artifacts_dir = p("artifacts_dir")
    releases_dir = p("releases_dir")
    artifact_dir = artifacts_dir / artifact_slug
    release_path = releases_dir / f"{artifact_slug}.tar.gz"

    # Clean previous build
    if artifact_dir.exists():
        shutil.rmtree(artifact_dir)
    artifact_dir.mkdir(parents=True, exist_ok=True)
    releases_dir.mkdir(parents=True, exist_ok=True)

    # Create subdirectories (no more lstm_dynamics or ppo_setpoint)
    for sub in ("preprocessing", "lstm_anomaly", "mpc"):
        (artifact_dir / sub).mkdir()

    missing_files: list[str] = []

    # --- preprocessing ---
    prep_dst = artifact_dir / "preprocessing"
    processed_dir = p("processed_dir")

    for fname in ("scaler.json", "feature_list.json"):
        if not _copy_if_exists(processed_dir / fname, prep_dst / fname):
            missing_files.append(f"processed/{fname}")

    obs_config_src = processed_dir / "observation_config.json"
    if not _copy_if_exists(obs_config_src, prep_dst / "observation_config.json"):
        alt = root / "Phase_1_PC_Training" / "configs" / "dataset.yaml"
        if alt.exists():
            with open(alt) as f:
                ds = yaml.safe_load(f)
            window_cfg = ds.get("window", {})
            scaler_cfg = ds.get("scaler", {})
            scaler_method = (
                scaler_cfg.get("method", "standard")
                if isinstance(scaler_cfg, dict)
                else scaler_cfg
            )
            obs_cfg = {
                "features": window_cfg.get("features", ds.get("features", [])),
                "window_size": window_cfg.get("window_size", ds.get("window_size", 50)),
                "stride": window_cfg.get("stride", ds.get("stride", 1)),
                "scaler": scaler_method or "standard",
            }
            with open(prep_dst / "observation_config.json", "w") as f:
                json.dump(obs_cfg, f, indent=2)
        else:
            missing_files.append("preprocessing/observation_config.json")

    # signal_registry: convert YAML → JSON
    sr_yaml = p("signal_registry")
    if not _yaml_to_json_file(sr_yaml, prep_dst / "signal_registry.json"):
        missing_files.append("signal_registry.yaml")

    # system_parameters: convert YAML → JSON
    sp_yaml = p("system_parameters")
    if not _yaml_to_json_file(sp_yaml, prep_dst / "system_parameters.json"):
        missing_files.append("system_parameters.yaml")

    # --- lstm_anomaly ---
    ano_src = p("lstm_anomaly_dir")
    ano_dst = artifact_dir / "lstm_anomaly"
    for fname in ("model.onnx", "thresholds.json", "metrics.json", "window_config.json"):
        if not _copy_if_exists(ano_src / fname, ano_dst / fname):
            missing_files.append(f"lstm_anomaly/{fname}")

    # --- mpc ---
    mpc_src = p("mpc_dir")
    mpc_dst = artifact_dir / "mpc"
    missing_files.extend(_bundle_mpc(mpc_src, mpc_dst))

    # --- top-level files ---
    created_at = datetime.now(timezone.utc).isoformat()
    manifest = _build_manifest(config, created_at)

    with open(artifact_dir / "manifest.json", "w") as f:
        json.dump(manifest, f, indent=2)

    _write_model_card(artifact_dir, config)

    checksums = _write_checksums(artifact_dir)

    # --- tar.gz release ---
    if release_path.exists():
        release_path.unlink()
    with tarfile.open(release_path, "w:gz") as tar:
        tar.add(artifact_dir, arcname=artifact_slug)

    # --- register in SQLite if historian exists ---
    db_path = root / "Phase_1_PC_Training" / "data" / "historian" / "ihcs.sqlite"
    _register_artifact(db_path, name, version, release_path, manifest, checksums)

    result = {
        "artifact_dir": str(artifact_dir),
        "release_path": str(release_path),
        "artifact_slug": artifact_slug,
        "manifest": manifest,
        "checksums": checksums,
        "missing_files": missing_files,
    }

    if missing_files:
        print(f"WARNING: {len(missing_files)} file(s) missing from artifact (models not trained yet?):")
        for mf in missing_files:
            print(f"  - {mf}")

    return result


if __name__ == "__main__":
    import sys
    config = sys.argv[1] if len(sys.argv) > 1 else "Phase_1_PC_Training/configs/export_raspi.yaml"
    root = sys.argv[2] if len(sys.argv) > 2 else "."
    result = package_for_raspi(config, root)
    print(json.dumps({k: v for k, v in result.items() if k != "checksums"}, indent=2))
    print(f"\nRelease: {result['release_path']}")
    print(f"Missing files: {len(result['missing_files'])}")
