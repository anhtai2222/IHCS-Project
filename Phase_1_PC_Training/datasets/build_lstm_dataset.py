"""Build ML-ready sliding-window datasets from the wide time-series CSV.

[2026-08-08] Split assignment and windowing moved into ``splitting.py`` and are
now gap-aware. Two properties of the 2026-08-07 acquisition forced it: the
series contains real holes (a 212 s gap inside one file, 16.6 minutes between
the two), and both files are monotonic command ramps, so a contiguous tail
split produced a test set whose operating range did not overlap the training
set's. See ``splitting.py`` for the full argument and DECISION_LOG [2026-08-08].
"""

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from sklearn.preprocessing import StandardScaler, MinMaxScaler

from Phase_1_PC_Training.datasets import splitting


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

    # 4. Split assignment
    n = len(df_feat)
    split_cfg = cfg["split"]
    train_frac = split_cfg["train_frac"]
    val_frac = split_cfg["val_frac"]
    test_frac = split_cfg.get("test_frac", 1.0 - train_frac - val_frac)
    strategy = split_cfg.get("strategy", "temporal")

    window_size = int(cfg["window"]["window_size"])
    stride = int(cfg["window"]["stride"])

    # Segment boundaries come from the timestamps, not from the file layout, so
    # a hole inside one acquisition is treated exactly like the gap between two.
    max_gap_s = float(split_cfg.get("max_segment_gap_s", 5.0))
    seg_ids = splitting.segment_ids(
        df_feat["timestamp_utc"].to_numpy(), max_gap_s=max_gap_s
    )

    if strategy == "blocked":
        codes = splitting.blocked_split_codes(
            n, train_frac, val_frac, test_frac,
            n_blocks=int(split_cfg.get("n_blocks", 100)),
            cycle_blocks=int(split_cfg.get("cycle_blocks",
                                           splitting.DEFAULT_CYCLE_BLOCKS)),
        )
    elif strategy == "temporal":
        codes = splitting.temporal_split_codes(n, train_frac, val_frac)
    else:
        raise ValueError(
            f"dataset.yaml split.strategy={strategy!r} (expected 'blocked' or 'temporal')"
        )

    # Purge the head of every run so no window straddles a split boundary. The
    # segment ids are folded in here too, which is what keeps windows off the
    # acquisition gaps.
    purge = int(split_cfg.get("purge_samples", window_size))
    codes = splitting.purge_run_starts(codes, seg_ids, purge)

    # 5. Fit scaler on TRAIN rows only
    scaler_method = cfg.get("scaler", {}).get("method", "standard")
    scaler = StandardScaler() if scaler_method == "standard" else MinMaxScaler()

    all_values = df_feat[features].fillna(0.0).values
    scaler.fit(all_values[codes == splitting.TRAIN])

    # 6. Transform the whole frame once; windows are cut out of it per split.
    scaled = scaler.transform(all_values).astype(np.float32)

    # 7. Sliding windows, confined to runs
    windows = {}
    starts = {}
    for name, code in splitting.SPLIT_CODES.items():
        runs = splitting.split_runs(codes, seg_ids, code)
        windows[name], starts[name] = splitting.windows_from_runs(
            scaled, runs, window_size, stride
        )

    # 8. Save outputs
    for name in ("train", "val", "test"):
        np.savez_compressed(
            str(out_dir / f"{name}_windows.npz"),
            windows=windows[name],
            # Row index of each window's first sample in the full series. The
            # evaluator aligns labels through these; a single offset only works
            # while a split is one contiguous block.
            start_rows=starts[name],
        )
    np.savez_compressed(
        str(out_dir / "split_index.npz"), codes=codes, segment_ids=seg_ids
    )

    # The exact frame the split indexes. `df_feat` is the wide CSV AFTER
    # resampling and NaN-dropping, so its row numbering is not the CSV's: on the
    # 2026-08-07 acquisition the resample adds 85 forward-filled rows. Every
    # consumer of `split_index.npz` must therefore read this file, not
    # `timeseries_wide.csv`, or its row indices are shifted against the split.
    df_feat.to_csv(out_dir / "dataset_frame.csv", index=False)

    _save_scaler(scaler, scaler_method, features, out_dir)
    _save_metadata(cfg, features, n, codes, seg_ids, strategy,
                   window_size, stride, purge, out_dir)
    _save_quality_report(df_feat, features, out_dir)
    _copy_config_snapshots(cfg, out_dir)

    summary = {
        "total_rows": n,
        "strategy": strategy,
        "segments": int(seg_ids.max()) + 1 if n else 0,
        "purged_rows": int((codes == splitting.PURGED).sum()),
        "train_rows": int((codes == splitting.TRAIN).sum()),
        "val_rows": int((codes == splitting.VAL).sum()),
        "test_rows": int((codes == splitting.TEST).sum()),
        "train_windows": len(windows["train"]),
        "val_windows": len(windows["val"]),
        "test_windows": len(windows["test"]),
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


def _save_metadata(cfg, features, n_total, codes, seg_ids, strategy,
                   window_size, stride, purge, out_dir: Path) -> None:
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

    # `train_end_idx`/`val_end_idx` only describe a contiguous split. They are
    # still written for the temporal strategy, and explicitly null otherwise so
    # a stale reader fails loudly instead of silently slicing the wrong rows.
    # `split_index.npz` is the authority in both cases.
    contiguous = strategy == "temporal"
    (out_dir / "split_config.json").write_text(
        json.dumps({
            "total_rows": n_total,
            "strategy": strategy,
            "authority": "split_index.npz",
            "train_end_idx": (int((codes == splitting.TRAIN).sum())
                              if contiguous else None),
            "val_end_idx": (int((codes != splitting.TEST).sum())
                            if contiguous else None),
            "purge_samples": purge,
            "n_segments": int(seg_ids.max()) + 1 if n_total else 0,
            "rows_per_split": splitting.summarise(codes, seg_ids),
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
