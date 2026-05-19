"""Build ML-ready sliding-window datasets from the wide time-series CSV."""

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from sklearn.preprocessing import StandardScaler, MinMaxScaler


def build_lstm_dataset(config_path: str) -> dict:
    """
    Full dataset build pipeline:
      1. Read timeseries_wide.csv
      2. Select configured features (drop rows where all features are NaN)
      3. Resample / forward-fill (if configured)
      4. Split by time: train / val / test (no shuffle)
      5. Fit scaler on TRAIN split only
      6. Transform all splits
      7. Create sliding windows
      8. Save .npz arrays and metadata JSON files

    Returns a summary dict.
    """
    cfg = _load_config(config_path)
    out_dir = Path(cfg["paths"]["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load wide CSV
    csv_path = cfg["paths"]["timeseries_csv"]
    df = pd.read_csv(csv_path, parse_dates=["timestamp_utc"])
    df = df.sort_values("timestamp_utc").reset_index(drop=True)

    # 2. Feature selection
    features = cfg["window"]["features"]
    missing_cols = [f for f in features if f not in df.columns]
    if missing_cols:
        raise ValueError(f"Features not found in CSV: {missing_cols}")

    df_feat = df[["timestamp_utc"] + features].copy()

    # 3. Resample / fill
    resample_ms = cfg["preprocessing"].get("resample_period_ms")
    max_fill_ms = cfg["preprocessing"].get("max_fill_gap_ms", 1000)
    if resample_ms and str(resample_ms) != "[TBD]":
        df_feat = _resample_fill(df_feat, int(resample_ms), int(max_fill_ms))

    # Drop rows where ALL feature columns are NaN
    df_feat = df_feat.dropna(subset=features, how="all").reset_index(drop=True)

    if len(df_feat) == 0:
        raise ValueError("No data remaining after preprocessing")

    # 4. Time-ordered split (no shuffle)
    n = len(df_feat)
    train_frac = cfg["split"]["train_frac"]
    val_frac = cfg["split"]["val_frac"]

    train_end = int(n * train_frac)
    val_end = train_end + int(n * val_frac)

    train_df = df_feat.iloc[:train_end].reset_index(drop=True)
    val_df = df_feat.iloc[train_end:val_end].reset_index(drop=True)
    test_df = df_feat.iloc[val_end:].reset_index(drop=True)

    # 5. Fit scaler on TRAIN only
    scaler_method = cfg.get("scaler", {}).get("method", "standard")
    scaler = StandardScaler() if scaler_method == "standard" else MinMaxScaler()

    train_values = train_df[features].fillna(0.0).values
    scaler.fit(train_values)

    # 6. Transform all splits
    def _transform(df_split: pd.DataFrame) -> np.ndarray:
        return scaler.transform(df_split[features].fillna(0.0).values).astype(np.float32)

    train_scaled = _transform(train_df)
    val_scaled = _transform(val_df)
    test_scaled = _transform(test_df)

    # 7. Sliding windows
    window_size = int(cfg["window"]["window_size"])
    stride = int(cfg["window"]["stride"])

    train_windows = _make_windows(train_scaled, window_size, stride)
    val_windows = _make_windows(val_scaled, window_size, stride)
    test_windows = _make_windows(test_scaled, window_size, stride)

    # 8. Save outputs
    np.savez_compressed(str(out_dir / "train_windows.npz"), windows=train_windows)
    np.savez_compressed(str(out_dir / "val_windows.npz"), windows=val_windows)
    np.savez_compressed(str(out_dir / "test_windows.npz"), windows=test_windows)

    _save_scaler(scaler, scaler_method, features, out_dir)
    _save_metadata(cfg, features, n, train_end, val_end, window_size, stride, out_dir)
    _save_quality_report(df_feat, features, out_dir)
    _copy_config_snapshots(cfg, out_dir)

    summary = {
        "total_rows": n,
        "train_rows": len(train_df),
        "val_rows": len(val_df),
        "test_rows": len(test_df),
        "train_windows": len(train_windows),
        "val_windows": len(val_windows),
        "test_windows": len(test_windows),
        "features": features,
        "window_size": window_size,
        "stride": stride,
    }
    print(f"Dataset built: {summary}")
    return summary


def _resample_fill(df: pd.DataFrame, period_ms: int, max_fill_ms: int) -> pd.DataFrame:
    df = df.set_index("timestamp_utc")
    freq = f"{period_ms}ms"
    df = df.resample(freq).mean()
    # Forward-fill up to max_fill_gap_ms / period_ms steps
    max_steps = max(1, max_fill_ms // period_ms)
    df = df.ffill(limit=max_steps)
    return df.reset_index()


def _make_windows(data: np.ndarray, window_size: int,
                  stride: int) -> np.ndarray:
    """Create sliding windows of shape (n_windows, window_size, n_features)."""
    n = len(data)
    if n < window_size:
        return np.empty((0, window_size, data.shape[1]), dtype=np.float32)
    starts = range(0, n - window_size + 1, stride)
    return np.stack([data[i: i + window_size] for i in starts])


def _save_scaler(scaler, method: str, features: list[str],
                 out_dir: Path) -> None:
    info: dict = {"method": method, "features": features}
    if hasattr(scaler, "mean_"):
        info["mean_"] = scaler.mean_.tolist()
        info["scale_"] = scaler.scale_.tolist()
    elif hasattr(scaler, "data_min_"):
        info["data_min_"] = scaler.data_min_.tolist()
        info["data_max_"] = scaler.data_max_.tolist()
        info["scale_"] = scaler.scale_.tolist()
        info["min_"] = scaler.min_.tolist()
    (out_dir / "scaler.json").write_text(json.dumps(info, indent=2))


def _save_metadata(cfg, features, n_total, train_end, val_end,
                   window_size, stride, out_dir: Path) -> None:
    ts = datetime.now(timezone.utc).isoformat()

    (out_dir / "feature_list.json").write_text(
        json.dumps(features, indent=2)
    )
    (out_dir / "window_config.json").write_text(
        json.dumps({
            "window_size": window_size,
            "stride": stride,
            "features": features,
            "created_at_utc": ts,
        }, indent=2)
    )
    (out_dir / "split_config.json").write_text(
        json.dumps({
            "total_rows": n_total,
            "train_end_idx": train_end,
            "val_end_idx": val_end,
            "train_frac": cfg["split"]["train_frac"],
            "val_frac": cfg["split"]["val_frac"],
            "test_frac": cfg["split"]["test_frac"],
            "shuffle": cfg["split"].get("shuffle", False),
            "created_at_utc": ts,
        }, indent=2)
    )


def _save_quality_report(df: pd.DataFrame, features: list[str],
                          out_dir: Path) -> None:
    report = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_rows": len(df),
        "features": {},
    }
    for feat in features:
        if feat in df.columns:
            col = df[feat]
            report["features"][feat] = {
                "null_count": int(col.isna().sum()),
                "null_frac": float(col.isna().mean()),
                "min": float(col.min()) if not col.isna().all() else None,
                "max": float(col.max()) if not col.isna().all() else None,
                "mean": float(col.mean()) if not col.isna().all() else None,
            }
    (out_dir / "data_quality_report.json").write_text(json.dumps(report, indent=2))


def _copy_config_snapshots(cfg: dict, out_dir: Path) -> None:
    for src_key, dest_name in [
        ("signal_registry", "signal_registry_snapshot.json"),
        ("plc_tag_mapping", "plc_tag_mapping_snapshot.json"),
        ("system_parameters", "system_parameters_snapshot.json"),
    ]:
        src = cfg.get("configs", {}).get(src_key)
        if src and Path(src).exists():
            dest = out_dir / dest_name
            try:
                with open(src) as f:
                    data = yaml.safe_load(f)
                dest.write_text(json.dumps(data, indent=2))
            except Exception:
                pass  # Snapshot is best-effort; don't block dataset build


def _load_config(config_path: str) -> dict:
    with open(config_path) as f:
        return yaml.safe_load(f)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build LSTM-ready sliding-window dataset from wide CSV"
    )
    parser.add_argument("--config",
                        default="Phase_1_PC_Training/configs/dataset.yaml")
    args = parser.parse_args()
    build_lstm_dataset(config_path=args.config)


if __name__ == "__main__":
    main()
