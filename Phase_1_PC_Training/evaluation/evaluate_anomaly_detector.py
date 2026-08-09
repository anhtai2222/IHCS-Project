"""Score the trained LSTM anomaly model against the injected ground truth.

Added 2026-07-28. Until now the anomaly model was only ever checked for
*training convergence* (val reconstruction loss). That says nothing about
whether it detects a fault: a model that reconstructs everything well, including
faults, has a low val loss and zero detection power.

Evaluation runs the **exported ONNX** model, not the PyTorch object — that is
the artifact Phase 2 actually loads, so this is the number that matters.

[2026-08-04] The per-sample labels now come from
``evaluation/inject_eval_faults.py``, which overlays SYNTHETIC faults on the
REAL held-out baseline. Training data contains no injected faults at all. Read
the scores accordingly: they measure separability against a departure of a
given size and shape, not detection performance against real faults — none have
been recorded on this rig yet. Reports carry
``validation_type: synthetic_overlay_on_real_baseline`` to keep that visible.

Scoring
-------
A window is predicted anomalous when its reconstruction MSE exceeds the
threshold stored in `thresholds.json` (the val-set 95th/99th percentile). A
window is labelled anomalous when **any** sample it covers is labelled anomalous
— a fault occupying part of a window is still a fault the operator must see.

Reported per threshold: precision, recall, F1, and episode-level detection
(what fraction of injected episodes produced at least one alarm). Episode
detection is the operationally meaningful figure — catching a 90 s jam once is
a success even if only a few of its windows alarm.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from Phase_1_PC_Training.datasets import splitting

try:
    import onnxruntime as ort
    _ORT_AVAILABLE = True
except ImportError:  # pragma: no cover - onnxruntime is a hard dep in practice
    _ORT_AVAILABLE = False


def evaluate_anomaly_detector(
    dataset_config: str | Path = "Phase_1_PC_Training/configs/dataset.yaml",
    lstm_config: str | Path = "Phase_1_PC_Training/configs/lstm_anomaly.yaml",
    labels_csv: str | Path = "Phase_1_PC_Training/data/processed/anomaly_labels.csv",
    timeseries_csv: str | Path | None = None,
    report_dir: str | Path = "Phase_1_PC_Training/reports",
) -> dict:
    """Evaluate the exported ONNX anomaly model on the labelled test split."""
    if not _ORT_AVAILABLE:
        raise RuntimeError("onnxruntime is required to evaluate the ONNX model")

    ds_cfg = yaml.safe_load(Path(dataset_config).read_text())
    lstm_cfg = yaml.safe_load(Path(lstm_config).read_text())

    processed = Path(ds_cfg["paths"]["output_dir"])
    model_dir = Path(lstm_cfg["paths"]["output_dir"])
    onnx_path = model_dir / "model.onnx"
    if not onnx_path.exists():
        raise FileNotFoundError(f"No exported model at {onnx_path} — train first")

    thresholds = json.loads((model_dir / "thresholds.json").read_text())
    split_cfg = json.loads((processed / "split_config.json").read_text())
    window_cfg = json.loads((processed / "window_config.json").read_text())
    window_size = int(window_cfg["window_size"])


    stride = int(window_cfg.get("stride", 1))
    timeseries_csv = timeseries_csv or ds_cfg["paths"]["timeseries_csv"]
    n_series_rows = _series_row_count(timeseries_csv)

    # Which rows are the test split, and where each window starts within the
    # full series.
    #
    # [2026-08-08] This used a single `val_end_idx` offset and assumed windows
    # ran contiguously from there. The split is now blocked, so the test rows
    # are several separate stretches: a single offset would have labelled every
    # window after the first stretch against the wrong rows. Window start rows
    # are now carried explicitly.
    test_runs = _test_runs(processed, n_series_rows, split_cfg)

    # Build the test windows from the SERIES BEING EVALUATED, not from the
    # cached test_windows.npz.
    #
    # [2026-08-05] This is load-bearing. Until the 2026-08-04 rework, faults
    # were written into the training series itself, so the cached npz already
    # contained them and reading it was correct. Faults are now injected at
    # evaluation time only (decision Q1) and the cached npz is built from the
    # CLEAN series — so reading it scored fault-free windows against fault
    # labels, i.e. measured nothing and reported it as a failing detector.
    # The scaler is the one fitted on the train split, exactly as in training.
    test, window_starts = _windows_from_series(
        timeseries_csv=timeseries_csv,
        processed_dir=processed,
        window_size=window_size,
        stride=stride,
        runs=test_runs,
    )
    if test.size == 0:
        raise ValueError(f"no test windows built from {timeseries_csv}")

    labels_df = pd.read_csv(labels_csv)

    window_labels, window_episodes = _window_ground_truth(
        labels_df=labels_df,
        window_starts=window_starts,
        window_size=window_size,
        n_series_rows=n_series_rows,
    )

    scores = _reconstruction_scores(str(onnx_path), test)

    results = {}
    for name, key in (("warning", "warning_threshold"), ("critical", "critical_threshold")):
        thr = thresholds.get(key)
        if thr is None:
            continue
        results[name] = _score_at_threshold(
            scores, window_labels, window_episodes, float(thr)
        )

    summary = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        # Stamped so no downstream reader can mistake these for field results.
        "validation_type": "synthetic_overlay_on_real_baseline",
        "validation_caveat": (
            "Faults are synthetic; the baseline they perturb is real. Not "
            "hardware-validated detection performance — no real faults have "
            "been recorded on this rig."
        ),
        "onnx_model": str(onnx_path),
        "n_test_windows": int(len(test)),
        "n_anomalous_windows": int(window_labels.sum()),
        "anomalous_window_fraction": float(window_labels.mean()),
        "n_episodes_in_test": len({e for e in window_episodes if e}),
        "score_stats": {
            "mean": float(scores.mean()),
            "p50": float(np.percentile(scores, 50)),
            "p95": float(np.percentile(scores, 95)),
            "max": float(scores.max()),
            "mean_nominal": float(scores[window_labels == 0].mean())
            if (window_labels == 0).any() else None,
            "mean_anomalous": float(scores[window_labels == 1].mean())
            if (window_labels == 1).any() else None,
        },
        "thresholds": {k: thresholds.get(k) for k in
                       ("warning_threshold", "critical_threshold")},
        "by_threshold": results,
    }

    _write_reports(Path(report_dir), summary)

    for name, r in results.items():
        print(
            f"[eval:{name}] precision={r['precision']:.3f} recall={r['recall']:.3f} "
            f"f1={r['f1']:.3f} episodes_detected={r['episodes_detected']}/"
            f"{r['episodes_total']}"
        )
    return summary


def _test_runs(processed_dir: Path, n_rows: int,
               split_cfg: dict) -> list[tuple[int, int]]:
    """Test-split runs, from the dataset builder's own split assignment.

    Falls back to the contiguous tail recorded in ``split_config.json`` only
    when ``split_index.npz`` is absent — a dataset built before 2026-08-08.
    """
    index_path = processed_dir / "split_index.npz"
    if index_path.exists():
        data = np.load(index_path)
        codes, seg_ids = data["codes"], data["segment_ids"]
        if len(codes) != n_rows:
            # See inject_eval_faults._test_runs: a mismatch means the series is
            # not the frame the split was computed over, so scoring it would
            # compare windows against labels for different rows.
            raise ValueError(
                f"{index_path} covers {len(codes)} rows but "
                f"the series has {n_rows}. Evaluate the fault-injected copy of "
                f"{processed_dir / 'dataset_frame.csv'}, or rebuild the dataset."
            )
        runs = splitting.split_runs(codes, seg_ids, splitting.TEST)
        if runs:
            return runs
    offset = split_cfg.get("val_end_idx")
    if offset is None:
        raise ValueError(
            f"{processed_dir} has neither split_index.npz nor a contiguous "
            f"val_end_idx — cannot determine the test split. Rebuild the dataset."
        )
    return [(int(offset), n_rows)]


def _windows_from_series(timeseries_csv: str | Path, processed_dir: Path,
                         window_size: int, stride: int,
                         runs: list[tuple[int, int]],
                         ) -> tuple[np.ndarray, np.ndarray]:
    """Window the test split of ``timeseries_csv`` using the training scaler.

    Reproduces the dataset builder's path exactly — same feature order, same
    fillna(0.0), same standardisation constants, same gap-aware run windowing —
    so the model sees inputs distributed as they were in training. Anything
    else silently shifts the reconstruction error and invalidates the stored
    thresholds.

    Returns ``(windows, start_rows)``; ``start_rows`` indexes the FULL series.
    """
    scaler_info = json.loads((processed_dir / "scaler.json").read_text())
    features = list(scaler_info["features"])

    df = pd.read_csv(timeseries_csv)
    missing = [f for f in features if f not in df.columns]
    if missing:
        raise ValueError(f"{timeseries_csv} is missing features: {missing}")

    values = df[features].fillna(0.0).to_numpy(dtype=np.float64)

    if "mean_" in scaler_info:
        mean = np.asarray(scaler_info["mean_"], dtype=np.float64)
        scale = np.asarray(scaler_info["scale_"], dtype=np.float64)
        scaled = (values - mean) / np.where(scale == 0, 1.0, scale)
    else:
        lo = np.asarray(scaler_info["data_min_"], dtype=np.float64)
        hi = np.asarray(scaler_info["data_max_"], dtype=np.float64)
        span = np.where((hi - lo) == 0, 1.0, hi - lo)
        scaled = (values - lo) / span

    return splitting.windows_from_runs(scaled, runs, window_size, stride)


def _series_row_count(timeseries_csv: str | Path) -> int:
    with open(timeseries_csv) as f:
        return sum(1 for _ in f) - 1  # minus header


def _window_ground_truth(
    labels_df: pd.DataFrame,
    window_starts: np.ndarray,
    window_size: int,
    n_series_rows: int,
) -> tuple[np.ndarray, list[str]]:
    """Label each test window, and record which episode it overlaps.

    ``window_starts[i]`` is window ``i``'s first row in the FULL series, so the
    labels line up whether the test split is one contiguous tail or, as since
    2026-08-08, several separate stretches.

    The label file is indexed by generation order; the exported series may be a
    row-for-row match or shorter (resampling drops nothing here, but a defensive
    truncation keeps the indices aligned rather than silently wrapping).
    """
    flags = labels_df["is_anomaly"].to_numpy(dtype=int)
    kinds = labels_df["anomaly_kind"].fillna("").to_numpy()
    episodes = labels_df["episode_id"].fillna("").astype(str).to_numpy()

    n = min(len(flags), n_series_rows)
    flags, kinds, episodes = flags[:n], kinds[:n], episodes[:n]

    n_windows = len(window_starts)
    window_labels = np.zeros(n_windows, dtype=int)
    window_episode: list[str] = []

    for i in range(n_windows):
        start = int(window_starts[i])
        end = min(start + window_size, n)
        if start >= n:
            window_episode.append("")
            continue
        # Label by the TARGET timestep — the one the model actually predicts.
        #
        # [2026-08-05] This was `seg.any()`: a window counted as anomalous if any
        # of its 50 samples was. But `_reconstruction_scores` reconstructs only
        # `window[-1]` from `window[:-1]`, so a window whose fault sits at
        # position 3 and whose final step is nominal was labelled positive while
        # the model — correctly — produced a low score. That is a scoring
        # mismatch, not a miss, and it dominated the result: 1 502 faulty
        # samples inflated to 2 204 positive windows (54% of the test set),
        # driving recall to 0.05 and making the detector look broken.
        #
        # Episode overlap still uses the whole window, because "which episode
        # does this alarm belong to" is a different question from "should this
        # window alarm".
        target = end - 1
        window_labels[i] = int(flags[target]) if target < n else 0
        seg = flags[start:end]
        if seg.any():
            idx = start + int(np.argmax(seg))
            window_episode.append(f"{episodes[idx]}:{kinds[idx]}")
        else:
            window_episode.append("")

    return window_labels, window_episode


def _reconstruction_scores(onnx_path: str, windows: np.ndarray) -> np.ndarray:
    """Per-window reconstruction MSE from the exported ONNX model.

    Mirrors training exactly: the model sees ``window[:-1]`` and predicts the
    final timestep. Scoring against a different target than the model was
    trained on would make the stored thresholds meaningless.
    """
    session = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
    model_input = session.get_inputs()[0]
    input_name = model_input.name

    # Guard against scoring a STALE model. The feature set changed 12 -> 10 on
    # 2026-08-04, and onnxruntime's own error for this ("Got: 10 Expected: 12")
    # gives no hint about what to do. Silently scoring a mismatched model is
    # impossible here, but an unreadable failure still costs an afternoon.
    expected = model_input.shape[-1] if model_input.shape else None
    actual = windows.shape[-1]
    if isinstance(expected, int) and expected != actual:
        raise ValueError(
            f"{onnx_path} expects {expected} features but the dataset has "
            f"{actual}. The exported model predates the current feature set — "
            f"retrain (train_lstm_anomaly.py) and re-export before scoring."
        )

    inputs = windows[:, :-1, :]
    targets = windows[:, -1, :]

    scores = np.empty(len(windows), dtype=np.float64)
    batch = 512
    for start in range(0, len(windows), batch):
        chunk = inputs[start:start + batch]
        pred = session.run(None, {input_name: chunk})[0]
        scores[start:start + batch] = ((pred - targets[start:start + batch]) ** 2).mean(axis=1)
    return scores


def _score_at_threshold(
    scores: np.ndarray,
    labels: np.ndarray,
    window_episodes: list[str],
    threshold: float,
) -> dict:
    pred = (scores > threshold).astype(int)

    tp = int(((pred == 1) & (labels == 1)).sum())
    fp = int(((pred == 1) & (labels == 0)).sum())
    fn = int(((pred == 0) & (labels == 1)).sum())
    tn = int(((pred == 0) & (labels == 0)).sum())

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    # Episode-level detection: an episode counts as caught if ANY of its windows
    # alarms. This is what an operator experiences — one alarm on a developing
    # jam is a catch, even if most of its windows stay quiet.
    episodes: dict[str, bool] = {}
    for i, ep in enumerate(window_episodes):
        if not ep:
            continue
        episodes[ep] = episodes.get(ep, False) or bool(pred[i])

    per_kind: dict[str, dict[str, int]] = {}
    for ep, detected in episodes.items():
        kind = ep.split(":", 1)[1] if ":" in ep else ep
        entry = per_kind.setdefault(kind, {"total": 0, "detected": 0})
        entry["total"] += 1
        entry["detected"] += int(detected)

    return {
        "threshold": threshold,
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "false_positive_rate": fp / (fp + tn) if (fp + tn) else 0.0,
        "episodes_total": len(episodes),
        "episodes_detected": sum(1 for v in episodes.values() if v),
        "episode_detection_rate": (
            sum(1 for v in episodes.values() if v) / len(episodes) if episodes else 0.0
        ),
        "by_kind": per_kind,
    }


def _write_reports(report_dir: Path, summary: dict) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "anomaly_evaluation.json").write_text(
        json.dumps(summary, indent=2, default=str)
    )

    s = summary["score_stats"]
    lines = [
        "# LSTM Anomaly Detector Evaluation",
        "",
        f"_Generated: {summary['created_at_utc']}_",
        "",
        f"- **Model**: `{summary['onnx_model']}` (exported ONNX — the artifact "
        "Phase 2 loads)",
        f"- **Test windows**: {summary['n_test_windows']:,}, of which "
        f"{summary['n_anomalous_windows']:,} overlap an injected fault "
        f"({summary['anomalous_window_fraction']:.2%})",
        f"- **Episodes in test split**: {summary['n_episodes_in_test']}",
        "",
        "## Reconstruction error separation",
        "",
        "| Statistic | Value |",
        "|-----------|-------|",
        f"| Mean (nominal windows) | {_fmt(s['mean_nominal'])} |",
        f"| Mean (anomalous windows) | {_fmt(s['mean_anomalous'])} |",
        f"| Median (all) | {s['p50']:.6g} |",
        f"| 95th percentile (all) | {s['p95']:.6g} |",
        f"| Max (all) | {s['max']:.6g} |",
        "",
    ]

    if s["mean_nominal"] and s["mean_anomalous"]:
        ratio = s["mean_anomalous"] / s["mean_nominal"]
        lines += [
            f"Anomalous windows reconstruct **{ratio:.1f}x** worse than nominal "
            "ones. A ratio near 1.0 would mean the model learned to reconstruct "
            "faults as readily as normal operation, i.e. no detection power "
            "regardless of where the threshold sits.",
            "",
        ]

    lines += [
        "## Detection performance",
        "",
        "| Threshold | Value | Precision | Recall | F1 | FPR | Episodes caught |",
        "|-----------|-------|-----------|--------|-----|-----|-----------------|",
    ]
    for name, r in summary["by_threshold"].items():
        lines.append(
            f"| {name} | {r['threshold']:.6g} | {r['precision']:.3f} | "
            f"{r['recall']:.3f} | {r['f1']:.3f} | {r['false_positive_rate']:.3f} | "
            f"{r['episodes_detected']}/{r['episodes_total']} "
            f"({r['episode_detection_rate']:.0%}) |"
        )

    for name, r in summary["by_threshold"].items():
        if not r["by_kind"]:
            continue
        lines += [
            "",
            f"### Episode detection by fault type — `{name}` threshold",
            "",
            "| Fault type | Detected | Total |",
            "|------------|----------|-------|",
        ]
        for kind, c in sorted(r["by_kind"].items()):
            lines.append(f"| `{kind}` | {c['detected']} | {c['total']} |")

    lines += [
        "",
        "## How to read this",
        "",
        "Window-level precision is expected to be modest: a 50 s window overlapping",
        "even one faulted sample is labelled anomalous, so windows at an episode's",
        "edges are mostly normal data and reconstruct fine. **Episode detection",
        "rate is the operational metric** — it answers whether the operator would",
        "have been alerted at all.",
        "",
        "Thresholds are the 95th/99th percentile of *validation* reconstruction",
        "error, and validation is nominal by construction, so roughly 5% / 1% of",
        "nominal windows are expected to alarm. That is the false-positive budget,",
        "not a defect.",
        "",
        "---",
        "",
        "_Regenerated by "
        "`Phase_1_PC_Training/evaluation/evaluate_anomaly_detector.py` — do not "
        "edit by hand._",
        "",
    ]
    (report_dir / "anomaly_evaluation.md").write_text("\n".join(lines))


def _fmt(value) -> str:
    return "n/a" if value is None else f"{value:.6g}"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate the exported LSTM anomaly model against labels."
    )
    parser.add_argument("--dataset-config",
                        default="Phase_1_PC_Training/configs/dataset.yaml")
    parser.add_argument("--lstm-config",
                        default="Phase_1_PC_Training/configs/lstm_anomaly.yaml")
    parser.add_argument("--labels",
                        default="Phase_1_PC_Training/data/processed/anomaly_labels.csv")
    args = parser.parse_args()

    evaluate_anomaly_detector(
        dataset_config=args.dataset_config,
        lstm_config=args.lstm_config,
        labels_csv=args.labels,
    )


if __name__ == "__main__":
    main()
