"""Overlay synthetic fault episodes on the REAL held-out baseline, for scoring.

[2026-08-04] This is the *only* surviving use of synthetic data in the pipeline,
and it is deliberately confined to evaluation. Decision Q1 in
``docs/technical/REAL_DATASET_FEATURE_SPEC.md``; DECISION_LOG.md [2026-08-04].

Why it exists
-------------
Removing ``synthesize_dataset.py`` removed the 15 labelled fault episodes that
were the only ground truth the detector was ever scored against. Training is
unaffected — the LSTM is an unsupervised reconstruction model and now trains on
real nominal data — but *reporting detection precision/recall* breaks without
labels. The real file contains at most five candidate events (four commanded
stops and one single-sample speed dropout), which is too few to support a
meaningful P/R/F1.

What this does and does not claim
---------------------------------
The faults are synthetic; the baseline they perturb is real. So the resulting
scores answer "can this detector, trained on this rig's real nominal behaviour,
separate that behaviour from a departure of this size and shape?" — which is a
genuine question. They do NOT establish detection performance against real
faults, because no real faults have been recorded yet. Every report this module
feeds is stamped ``validation_type: synthetic_overlay_on_real_baseline`` so the
distinction cannot be lost downstream.

Faults are confined to the TEST split. The anomaly thresholds are the
validation-set 95th/99th percentiles, so contaminating train or val would
inflate the thresholds and blind the detector against its own test set.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from Phase_1_PC_Training.datasets import splitting
from Phase_1_PC_Training.preprocessing.derive_signals import _compute_derived_row


VALIDATION_TYPE = "synthetic_overlay_on_real_baseline"

#: Raw channels a fault is allowed to perturb. Everything else in the feature
#: set is recomputed from these, so a fault stays physically self-consistent —
#: injecting straight into a derived column would produce a sample no plant
#: could ever emit and make the detector look better than it is.
RAW_CHANNELS = ("speed_rpm", "voltage_v", "current_a")


def _fault_shape(kind: str, progress: float) -> dict[str, float]:
    """Multiplicative/additive perturbation for one fault kind at ``progress``.

    ``progress`` runs 0 -> 1 across the episode. Each profile ramps in and out
    rather than switching instantly: a step discontinuity is trivially
    detectable by any model and would flatter the result.
    """
    ramp = float(np.sin(np.pi * min(max(progress, 0.0), 1.0)))

    if kind == "belt_overload":
        # More load: current climbs, speed droops at unchanged command.
        return {"current_a": 1.0 + 1.8 * ramp, "speed_rpm": 1.0 - 0.10 * ramp}
    if kind == "mechanical_jam":
        # Speed collapses while current spikes — the classic signature.
        return {"current_a": 1.0 + 4.0 * ramp, "speed_rpm": 1.0 - 0.55 * ramp}
    if kind == "supply_sag":
        # Rail droops, so speed follows it down (this rig is open loop).
        return {"voltage_v": 1.0 - 0.25 * ramp, "speed_rpm": 1.0 - 0.25 * ramp}
    if kind == "sensor_dropout":
        # Encoder reads low while the electrical side is unchanged.
        return {"speed_rpm": 1.0 - 0.85 * ramp}
    if kind == "brush_wear":
        # Loses RPM per volt: the failure speed_per_volt_rpm_v exists to catch.
        return {"speed_rpm": 1.0 - 0.12 * ramp, "current_a": 1.0 + 0.6 * ramp}
    raise ValueError(f"unknown fault kind: {kind}")


DEFAULT_EPISODES = [
    {"kind": "belt_overload", "count": 4, "duration_s": (60, 180)},
    {"kind": "mechanical_jam", "count": 3, "duration_s": (30, 90)},
    {"kind": "supply_sag", "count": 3, "duration_s": (40, 120)},
    {"kind": "sensor_dropout", "count": 3, "duration_s": (20, 60)},
    {"kind": "brush_wear", "count": 2, "duration_s": (120, 300)},
]

#: Share of TEST rows the injected episodes may occupy.
#:
#: [2026-08-08] Added because the durations above are absolute seconds, so the
#: fault load depends entirely on how big the test split happens to be. On the
#: blocked split (2 123 test rows) the unscaled budget filled 54% of them, and a
#: precision figure against a 54% base rate says very little — a detector that
#: alarmed unconditionally would score 0.54. Scaling to a declared fraction
#: keeps precision interpretable and comparable between runs.
#:
#: Real fault rates are far below this. 0.15 is an evaluation convenience, not a
#: prior: it is high enough to yield episodes to measure and low enough that
#: precision still discriminates. The realised value is reported as
#: `anomalous_fraction_of_test` and must be quoted alongside precision.
TARGET_ANOMALOUS_FRACTION_OF_TEST = 0.15

#: Never shrink an episode below this; shorter than ~10 samples at 1 Hz and a
#: "fault" is an outlier, not an episode a detector should be judged on.
MIN_EPISODE_SAMPLES = 10


def _duration_scale(episodes: list[dict], test_rows: int, dt_s: float,
                    target_fraction: float) -> float:
    """Factor to bring the expected fault load down to ``target_fraction``.

    Clamped at 1.0: this only ever shortens episodes. A test split large enough
    to absorb the full budget keeps it unchanged, so a bigger acquisition does
    not silently change what is being measured.
    """
    expected_s = sum(
        spec["count"] * 0.5 * (spec["duration_s"][0] + spec["duration_s"][1])
        for spec in episodes
    )
    expected_samples = expected_s / max(dt_s, 1e-9)
    if expected_samples <= 0:
        return 1.0
    return float(min(1.0, target_fraction * test_rows / expected_samples))


def inject_eval_faults(
    timeseries_csv: str | Path = "Phase_1_PC_Training/data/processed/dataset_frame.csv",
    dataset_config: str | Path = "Phase_1_PC_Training/configs/dataset.yaml",
    project_config: str | Path = "Phase_1_PC_Training/configs/project.yaml",
    system_params: str | Path = "Phase_1_PC_Training/configs/system_parameters.yaml",
    output_csv: str | Path = "Phase_1_PC_Training/data/processed/timeseries_wide_eval.csv",
    labels_csv: str | Path = "Phase_1_PC_Training/data/processed/anomaly_labels.csv",
    report_out: str | Path = "Phase_1_PC_Training/reports/eval_fault_injection.json",
    seed: int = 20260804,
) -> dict:
    """Write a test-split-perturbed copy of the series plus per-sample labels."""
    df = pd.read_csv(timeseries_csv, parse_dates=["timestamp_utc"])
    df = df.sort_values("timestamp_utc").reset_index(drop=True)

    ds_cfg = yaml.safe_load(Path(dataset_config).read_text())
    test_frac = float(ds_cfg["split"]["test_frac"])
    proj_cfg = yaml.safe_load(Path(project_config).read_text())
    derive_cfg = proj_cfg.get("derive_signals", {})
    sys_cfg = yaml.safe_load(Path(system_params).read_text())

    n = len(df)
    rng = np.random.default_rng(seed)

    # Which rows are the test split. Read from the builder's own assignment
    # rather than recomputed from `test_frac`: since 2026-08-08 the split is
    # blocked, so the test rows are several stretches spread through the run
    # instead of one contiguous tail. Recomputing a tail here would place
    # episodes on rows the model trained on — inflating the thresholds and
    # scoring the detector against its own training data.
    test_runs = _test_runs(processed_dir=Path(ds_cfg["paths"]["output_dir"]),
                           n_rows=n, test_frac=test_frac)

    missing = [c for c in RAW_CHANNELS if c not in df.columns]
    if missing:
        raise ValueError(f"{timeseries_csv} is missing raw channels: {missing}")

    dt_s = _median_dt_s(df["timestamp_utc"])
    labels = np.zeros(n, dtype=int)
    episode_id = np.zeros(n, dtype=int)
    # The evaluator groups by kind, so the label file carries it per sample.
    anomaly_kind = np.array([""] * n, dtype=object)
    episodes: list[dict] = []

    # Place non-overlapping episodes inside the test split only. An episode must
    # also fit inside ONE test run: straddling two would spread a single fault
    # across an acquisition gap, and the samples in between are not test rows.
    occupied = np.zeros(n, dtype=bool)
    run_weights = np.array([b - a for a, b in test_runs], dtype=float)
    run_weights /= run_weights.sum()
    test_rows = int(sum(b - a for a, b in test_runs))
    scale = _duration_scale(DEFAULT_EPISODES, test_rows, dt_s,
                            TARGET_ANOMALOUS_FRACTION_OF_TEST)
    next_id = 1
    for spec in DEFAULT_EPISODES:
        lo_s, hi_s = spec["duration_s"]
        lo_n = max(MIN_EPISODE_SAMPLES, int(lo_s / dt_s * scale))
        hi_n = max(lo_n, int(hi_s / dt_s * scale))
        for _ in range(int(spec["count"])):
            length = int(rng.integers(lo_n, hi_n + 1))
            placed = False
            for _attempt in range(200):
                # Pick a run in proportion to its length, so episodes are spread
                # evenly over test *rows* rather than over test *runs*.
                run_a, run_b = test_runs[int(rng.choice(len(test_runs), p=run_weights))]
                if run_b - run_a <= length:
                    continue
                start = int(rng.integers(run_a, run_b - length))
                if occupied[start:start + length].any():
                    continue
                occupied[start:start + length] = True
                placed = True
                break
            if not placed:
                continue

            for k in range(length):
                shape = _fault_shape(spec["kind"], k / max(length - 1, 1))
                for channel, factor in shape.items():
                    df.at[start + k, channel] = float(df.at[start + k, channel]) * factor
            labels[start:start + length] = 1
            episode_id[start:start + length] = next_id
            anomaly_kind[start:start + length] = spec["kind"]
            episodes.append({
                "episode_id": next_id,
                "kind": spec["kind"],
                "start_index": int(start),
                "length_samples": int(length),
                "start_timestamp": str(df.at[start, "timestamp_utc"]),
            })
            next_id += 1

    # Recompute every derived feature from the perturbed raw channels, using the
    # SAME function the pipeline uses — a second copy of these formulas would
    # drift from the trained model's definition of its own inputs.
    df = _recompute_derived(df, derive_cfg, sys_cfg, dt_s)

    out_csv = Path(output_csv)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_csv, index=False)

    labels_path = Path(labels_csv)
    labels_path.parent.mkdir(parents=True, exist_ok=True)
    with open(labels_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["timestamp_utc", "is_anomaly", "anomaly_kind", "episode_id"])
        for i in range(n):
            w.writerow([
                df.at[i, "timestamp_utc"], int(labels[i]),
                anomaly_kind[i], int(episode_id[i]) or "",
            ])

    report = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "validation_type": VALIDATION_TYPE,
        "warning": (
            "Faults are SYNTHETIC; the baseline they perturb is REAL. These "
            "labels do not establish detection performance against real faults "
            "— none have been recorded on this rig yet."
        ),
        "source_csv": str(timeseries_csv),
        "rows": n,
        "test_runs": [[int(a), int(b)] for a, b in test_runs],
        "test_rows": test_rows,
        "sample_period_s": dt_s,
        "duration_scale": round(scale, 4),
        "target_anomalous_fraction_of_test": TARGET_ANOMALOUS_FRACTION_OF_TEST,
        # The base rate precision is measured against. Quote it next to any
        # precision figure or the number cannot be interpreted.
        "anomalous_fraction_of_test": round(
            float(labels.sum()) / max(test_rows, 1), 6),
        "episodes": episodes,
        "n_episodes": len(episodes),
        "anomalous_samples": int(labels.sum()),
        "anomalous_fraction": round(float(labels.mean()), 6),
        "outputs": {"timeseries_csv": str(out_csv), "labels_csv": str(labels_path)},
    }
    Path(report_out).parent.mkdir(parents=True, exist_ok=True)
    Path(report_out).write_text(json.dumps(report, indent=2))
    return report


def _test_runs(processed_dir: Path, n_rows: int,
               test_frac: float) -> list[tuple[int, int]]:
    """Test-split runs, from the dataset builder's own split assignment.

    Falls back to the contiguous tail only when ``split_index.npz`` is absent —
    i.e. a dataset built before 2026-08-08 — so an old processed directory still
    evaluates instead of erroring out.
    """
    index_path = processed_dir / "split_index.npz"
    if not index_path.exists():
        # A processed directory built before 2026-08-08.
        return [(int(n_rows * (1.0 - test_frac)), n_rows)]

    data = np.load(index_path)
    codes, seg_ids = data["codes"], data["segment_ids"]
    if len(codes) != n_rows:
        # Refuse rather than fall back. A length mismatch means the series being
        # injected is not the frame the split was computed over, so every row
        # index here is shifted — episodes would land partly on training rows
        # and the thresholds they are scored against would be contaminated.
        # Silently degrading to a contiguous tail hides exactly that.
        raise ValueError(
            f"{index_path} covers {len(codes)} rows but the series has "
            f"{n_rows}. Inject faults into "
            f"{processed_dir / 'dataset_frame.csv'} — the frame the split was "
            f"built from — or rebuild the dataset."
        )
    runs = splitting.split_runs(codes, seg_ids, splitting.TEST)
    if not runs:
        raise ValueError(f"{index_path} assigns no rows to the test split")
    return runs


def _median_dt_s(stamps: pd.Series) -> float:
    deltas = stamps.diff().dt.total_seconds().dropna()
    return float(deltas.median()) if not deltas.empty else 1.0


def _recompute_derived(df: pd.DataFrame, derive_cfg: dict,
                       sys_cfg: dict, dt_s: float) -> pd.DataFrame:
    """Rebuild derived columns row-by-row via ``derive_signals``' own routine."""
    window_s = float(derive_cfg.get("current_filter_window_s", 15.0))
    window_n = max(1, int(round(window_s / (dt_s or 1.0))))

    sys_params = {
        "max_safe_current_a": float(sys_cfg.get("safety", {}).get(
            "max_safe_current_a", 0.15)),
        "default_dt_s": dt_s,
        "current_filter_window_s": window_s,
    }

    history: deque = deque(maxlen=window_n)
    prev: dict[str, float] = {}
    prev_derived: dict[str, float] = {}
    collected: dict[str, list[float]] = {}

    # Per-row dt, measured exactly as derive_signals measures it. Using the
    # median instead would make rate-normalised signals (accel_rpm_s) disagree
    # with the training copy on every row that follows a sampling gap, so the
    # untouched part of the series would no longer be bit-identical — and the
    # whole point of this file is that only the injected regions differ.
    stamps = pd.to_datetime(df["timestamp_utc"])
    row_dt = np.asarray(stamps.diff().dt.total_seconds().to_numpy(), dtype=float).copy()
    row_dt[0] = dt_s
    row_dt = np.where((row_dt > 0) & np.isfinite(row_dt), row_dt, dt_s)

    for i in range(len(df)):
        row = {c: float(df.at[i, c]) for c in df.columns if c != "timestamp_utc"}
        history.append(row["current_a"])
        derived, _ = _compute_derived_row(
            row=row, prev=prev, prev_derived=prev_derived, dt=float(row_dt[i]),
            error_integral=0.0, sys_params=sys_params, delta_first=0.0,
            current_history=history,
        )
        for name, (value, _formula) in derived.items():
            collected.setdefault(name, []).append(value)
        prev = dict(row)
        prev_derived = {k: v for k, (v, _) in derived.items()}

    for name, values in collected.items():
        if name in df.columns:
            df[name] = values
    return df


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Overlay synthetic faults on the real test split, for scoring only"
    )
    parser.add_argument(
        "--timeseries",
        default="Phase_1_PC_Training/data/processed/dataset_frame.csv",
        help="Series to perturb. Must be the frame split_index.npz was built "
             "over — the dataset builder writes it as dataset_frame.csv")
    parser.add_argument(
        "--out",
        default="Phase_1_PC_Training/data/processed/timeseries_wide_eval.csv")
    parser.add_argument(
        "--labels",
        default="Phase_1_PC_Training/data/processed/anomaly_labels.csv")
    parser.add_argument("--seed", type=int, default=20260804)
    args = parser.parse_args()

    report = inject_eval_faults(
        timeseries_csv=args.timeseries,
        output_csv=args.out,
        labels_csv=args.labels,
        seed=args.seed,
    )
    print(json.dumps(report, indent=2)[:2000])


if __name__ == "__main__":
    main()
