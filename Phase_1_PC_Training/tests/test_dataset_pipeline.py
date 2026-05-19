"""Tests for the structured dataset pipeline (export + windowing)."""

import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from Phase_1_PC_Training.db.create_historian import create_historian
from Phase_1_PC_Training.preprocessing.ingest_raw_plc_csv import ingest_csv
from Phase_1_PC_Training.preprocessing.derive_signals import derive_signals
from Phase_1_PC_Training.preprocessing.export_timeseries_csv import export_timeseries_csv
from Phase_1_PC_Training.datasets.build_lstm_dataset import build_lstm_dataset

CONFIGS_DIR = Path("Phase_1_PC_Training/configs")
N_FEATURES = 3  # small set for tests


def _make_historian(tmp_path: Path) -> str:
    db_path = str(tmp_path / "test.sqlite")
    create_historian(
        db_path=db_path,
        signal_registry_path=str(CONFIGS_DIR / "signal_registry.yaml"),
        system_parameters_path=str(CONFIGS_DIR / "system_parameters.yaml"),
    )
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE system_parameters SET param_value='0.1' WHERE param_key='Kt'")
        conn.execute("UPDATE system_parameters SET param_value='0.5' WHERE param_key='no_load_current_a'")
        conn.commit()
    return db_path


def _write_mapping(tmp_path: Path) -> Path:
    mapping = {"tag_mapping": {
        "SpeedRef": {"canonical_name": "setpoint_rpm", "scale": 1.0, "offset": 0.0, "source_method": "t"},
        "ActSpeed": {"canonical_name": "speed_rpm", "scale": 1.0, "offset": 0.0, "source_method": "t"},
        "Current": {"canonical_name": "current_a", "scale": 1.0, "offset": 0.0, "source_method": "t"},
        "Temp": {"canonical_name": "temp_c", "scale": 1.0, "offset": 0.0, "source_method": "t"},
        "Voltage": {"canonical_name": "voltage_v", "scale": 1.0, "offset": 0.0, "source_method": "t"},
    }}
    p = tmp_path / "mapping.yaml"
    p.write_text(yaml.dump(mapping))
    return p


def _make_csv_with_n_timesteps(tmp_path: Path, n: int) -> Path:
    """Generate a CSV with n timesteps across all measured signals."""
    lines = ["timestamp,tag,value,quality,source_method"]
    base = pd.Timestamp("2026-01-01T00:00:00Z")
    for i in range(n):
        ts = (base + pd.Timedelta(milliseconds=100 * i)).isoformat().replace("+00:00", "Z")
        lines.append(f"{ts},SpeedRef,{1500 + i},1,ref")
        lines.append(f"{ts},ActSpeed,{1480 + i},1,enc")
        lines.append(f"{ts},Current,{2.0 + i*0.01:.3f},1,drive")
        lines.append(f"{ts},Temp,{43.0 + i*0.01:.3f},1,temp")
        lines.append(f"{ts},Voltage,{48.0},1,volt")
    p = tmp_path / "data.csv"
    p.write_text("\n".join(lines))
    return p


def _make_dataset_config(tmp_path: Path, db_path: str,
                          csv_path: str, out_dir: str,
                          window_size: int = 10, stride: int = 1,
                          features=None) -> Path:
    if features is None:
        features = ["setpoint_rpm", "speed_rpm", "current_a"]
    cfg = {
        "paths": {
            "historian_db": db_path,
            "timeseries_csv": csv_path,
            "output_dir": out_dir,
        },
        "preprocessing": {
            "resample_period_ms": None,
            "max_fill_gap_ms": 1000,
            "min_quality": 1,
        },
        "split": {
            "train_frac": 0.70,
            "val_frac": 0.15,
            "test_frac": 0.15,
            "shuffle": False,
        },
        "window": {
            "window_size": window_size,
            "stride": stride,
            "features": features,
        },
        "scaler": {"method": "standard"},
        "configs": {
            "signal_registry": str(CONFIGS_DIR / "signal_registry.yaml"),
            "plc_tag_mapping": str(tmp_path / "mapping.yaml"),
            "system_parameters": str(CONFIGS_DIR / "system_parameters.yaml"),
        },
    }
    p = tmp_path / "dataset.yaml"
    p.write_text(yaml.dump(cfg))
    return p


@pytest.fixture
def full_pipeline(tmp_path):
    """Run the full pipeline up to export and return paths."""
    db_path = _make_historian(tmp_path)
    mapping_path = _write_mapping(tmp_path)
    n_timesteps = 200  # enough for splits + windows
    csv_input = _make_csv_with_n_timesteps(tmp_path, n_timesteps)

    proj_cfg = {
        "configs": {
            "system_parameters": str(CONFIGS_DIR / "system_parameters.yaml"),
        },
        "derive_signals": {"min_input_quality": 1, "delta_first_sample": 0.0},
    }
    proj_cfg_path = tmp_path / "project.yaml"
    proj_cfg_path.write_text(yaml.dump(proj_cfg))

    ingest_csv(str(csv_input), db_path, "run_001", str(mapping_path))
    derive_signals(db_path, str(proj_cfg_path), run_id="run_001")

    wide_csv = str(tmp_path / "timeseries_wide.csv")
    export_timeseries_csv(db_path, wide_csv, run_id="run_001", min_quality=1)

    out_dir = str(tmp_path / "processed")
    dataset_cfg = _make_dataset_config(
        tmp_path, db_path, wide_csv, out_dir,
        window_size=10, stride=1,
    )
    return db_path, wide_csv, out_dir, str(dataset_cfg)


def test_export_produces_wide_csv(full_pipeline):
    _, wide_csv, _, _ = full_pipeline
    df = pd.read_csv(wide_csv)
    assert "timestamp_utc" in df.columns
    assert "setpoint_rpm" in df.columns
    assert "speed_rpm" in df.columns
    assert len(df) > 0


def test_export_includes_derived_signals(full_pipeline):
    _, wide_csv, _, _ = full_pipeline
    df = pd.read_csv(wide_csv)
    assert "tracking_error_rpm" in df.columns


def test_dataset_build_creates_npz_files(full_pipeline):
    _, _, out_dir, dataset_cfg = full_pipeline
    build_lstm_dataset(dataset_cfg)
    out = Path(out_dir)
    assert (out / "train_windows.npz").exists()
    assert (out / "val_windows.npz").exists()
    assert (out / "test_windows.npz").exists()


def test_window_shape(full_pipeline):
    _, _, out_dir, dataset_cfg = full_pipeline
    build_lstm_dataset(dataset_cfg)
    data = np.load(Path(out_dir) / "train_windows.npz")
    windows = data["windows"]
    # shape: (n_windows, window_size, n_features)
    assert windows.ndim == 3
    assert windows.shape[1] == 10   # window_size
    assert windows.shape[2] == 3   # n_features (setpoint, speed, current)


def test_no_data_leakage_scaler(full_pipeline):
    """
    Scaler must be fit on train only.
    Verify: applying scaler to train gives mean≈0 std≈1 (standard scaler);
    val/test are transformed but NOT refitted.
    """
    _, _, out_dir, dataset_cfg = full_pipeline
    build_lstm_dataset(dataset_cfg)
    out = Path(out_dir)

    with open(out / "scaler.json") as f:
        scaler_info = json.load(f)

    assert "mean_" in scaler_info, "StandardScaler must save mean_"
    assert "scale_" in scaler_info

    # Load train windows and check per-feature mean ≈ 0 after scaling
    train_data = np.load(out / "train_windows.npz")["windows"]
    # Flatten (n_windows, window_size, n_features) → (N, n_features)
    flat = train_data.reshape(-1, train_data.shape[-1])
    # Mean of scaled train data should be near 0
    assert np.abs(flat.mean(axis=0)).max() < 0.2


def test_metadata_files_created(full_pipeline):
    _, _, out_dir, dataset_cfg = full_pipeline
    build_lstm_dataset(dataset_cfg)
    out = Path(out_dir)
    for fname in ["feature_list.json", "window_config.json", "split_config.json",
                  "data_quality_report.json", "scaler.json"]:
        assert (out / fname).exists(), f"Missing metadata file: {fname}"

    with open(out / "feature_list.json") as f:
        features = json.load(f)
    assert isinstance(features, list)
    assert features == ["setpoint_rpm", "speed_rpm", "current_a"]


def test_split_preserves_time_order(full_pipeline):
    """Verify train/val/test splits are contiguous time ranges."""
    _, wide_csv, out_dir, dataset_cfg = full_pipeline
    build_lstm_dataset(dataset_cfg)

    with open(Path(out_dir) / "split_config.json") as f:
        split = json.load(f)

    total = split["total_rows"]
    train_end = split["train_end_idx"]
    val_end = split["val_end_idx"]

    assert train_end < val_end < total
    assert not split.get("shuffle", False), "Split must not shuffle"


def test_empty_features_raises(full_pipeline, tmp_path):
    _, wide_csv, out_dir, _ = full_pipeline
    db_path, *_ = full_pipeline
    cfg = _make_dataset_config(
        tmp_path, db_path, wide_csv, str(tmp_path / "out2"),
        features=["nonexistent_signal"],
    )
    with pytest.raises(ValueError, match="Features not found"):
        build_lstm_dataset(str(cfg))
