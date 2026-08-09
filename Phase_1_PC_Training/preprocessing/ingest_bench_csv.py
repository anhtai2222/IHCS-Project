"""Ingest the real bench-rig acquisition CSV into the historian's long format.

[2026-08-04] This module REPLACES ``synthesize_dataset.py``. The rig now
produces a file with real temporal structure (speed acf(1) = 0.9986), so the
training series is measured rather than generated. See
``docs/technical/REAL_DATASET_FEATURE_SPEC.md``.

Two acquisition layouts are supported, selected by
``raw_source_mapping.yaml: source.format``:

``wide_headerless`` (``ai_training_data4.csv``, 2026-08-04)
    5 columns, no header, elapsed "MM:SS.f" clock that wraps every 60 min:
    time, speed_rpm, voltage_v, current_a, cmd_register.

``wide_headered`` (``ai_training_data6/7.csv``, 2026-08-08)
    6 columns WITH a header, absolute wall-clock timestamps:
    Time, INA_V, INA_A, INA_W, D120, D8116. Column identity comes from the
    header name via ``raw_column_mapping``, and a column mapped to
    ``canonical_name: null`` is dropped — which is how the redundant ``INA_W``
    (== INA_V * INA_A) is kept out of the historian.

Output: the long-format CSV ``ingest_raw_plc_csv.py`` already consumes
        (timestamp,tag,value,quality,source_method), plus a wide CSV and a
        calibration/ingestion report.

The transformations applied here are the ones the raw file *requires* to be
usable at all; each is declared in ``raw_source_mapping.yaml: ingestion`` and
each is reported, never silent:

  R1  unwrap the clock, when it is an elapsed one that rolls over
  R2  resample onto a uniform 1 Hz grid (native period varies 0.5-9.2 s)
  R3  forward-fill gaps <= max_fill_gap_s, drop the rest
  R4  despike the command register (short zero-runs while the motor still
      turns are read glitches, not commanded stops)
  R5  preserve genuine commanded stops
  R6  never upsample

Multiple acquisition files are ingested as SEPARATE SEGMENTS
(``ingest_bench_sources``), one historian run each. They are never concatenated
into a single series: ``ai_training_data6.csv`` and ``ai_training_data7.csv``
are 16.6 minutes apart, and joining them would manufacture one 997-second
"sample step" that ``derive_signals`` would turn into a fictitious acceleration
and the window builder would straddle.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import yaml


QUALITY_MEASURED = 1
QUALITY_REPAIRED = 2

# Canonical signals this module emits, and the PLC tag each is written under.
_TAGS = {
    "speed_rpm": "SPD_ACT",
    "voltage_v": "VDC_BUS",
    "current_a": "CUR_ACT",
    "setpoint_rpm": "SPD_SET",
}


def load_mapping(mapping_path: str) -> dict:
    with open(mapping_path) as f:
        return yaml.safe_load(f)


# --------------------------------------------------------------------------
# R1 — timestamp
# --------------------------------------------------------------------------
def parse_elapsed_mm_ss(values: list[str]) -> tuple[np.ndarray, int]:
    """Parse "MM:SS.f" and unwrap the 60-minute rollover.

    The acquisition clock has no hour or date field, so it counts 0..59:59.9
    and restarts. A raw parse therefore runs backwards once per hour, which
    would scramble every ordering and every dt downstream.

    Returns ``(seconds_since_start, n_wraps)``.
    """
    secs = np.empty(len(values), dtype=float)
    for i, raw in enumerate(values):
        text = raw.strip()
        if ":" not in text:
            raise ValueError(f"row {i}: unparseable timestamp {raw!r}")
        minute, second = text.split(":", 1)
        secs[i] = int(minute) * 60.0 + float(second)

    if len(secs) > 1:
        wraps = np.diff(secs) < -100.0        # a real step never jumps back 100 s
        secs[1:] += np.cumsum(wraps) * 3600.0
        n_wraps = int(wraps.sum())
    else:
        n_wraps = 0

    return secs - secs[0], n_wraps


def parse_absolute_iso(values: list[str]) -> tuple[np.ndarray, datetime]:
    """Parse an absolute "YYYY-MM-DD HH:MM:SS.f" clock.

    Returns ``(seconds_since_first_sample, first_timestamp)``. Unlike the
    elapsed format there is no rollover to undo, so the only thing that can go
    wrong is a non-monotonic file — which the caller checks and refuses.

    The absolute start time is returned rather than discarded so the historian
    carries the acquisition's REAL wall clock. That is what makes the gap
    between two acquisition files visible in the data instead of collapsing
    into an apparently continuous series.
    """
    stamps: list[datetime] = []
    for i, raw in enumerate(values):
        text = raw.strip()
        try:
            stamps.append(datetime.fromisoformat(text))
        except ValueError as exc:
            raise ValueError(f"row {i}: unparseable timestamp {raw!r}") from exc

    start = stamps[0]
    secs = np.array([(s - start).total_seconds() for s in stamps], dtype=float)
    return secs, start


# --------------------------------------------------------------------------
# R2/R3 — uniform grid
# --------------------------------------------------------------------------
def resample_uniform(
    t_s: np.ndarray,
    channels: dict[str, np.ndarray],
    period_s: float,
    max_fill_gap_s: float,
    median_channels: tuple[str, ...] = ("cmd_register",),
) -> tuple[np.ndarray, dict[str, np.ndarray], dict]:
    """Bin samples onto a uniform grid; forward-fill short holes, drop long ones.

    Every downstream consumer — the LSTM window builder and the state-space fit
    — assumes a fixed dt. The native period here varies from 0.5 s to 9.2 s, so
    a uniform grid is not cosmetic: without it ``accel_rpm_s`` and the
    identified ``A`` matrix are both wrong.

    A command register is resampled by MEDIAN, not mean: averaging two discrete
    levels invents a command that was never issued.
    """
    n_bins = int(math.floor(t_s[-1] / period_s)) + 1
    bin_idx = np.clip((t_s / period_s).astype(int), 0, n_bins - 1)

    out: dict[str, np.ndarray] = {}
    occupied = np.zeros(n_bins, dtype=bool)
    np.logical_or.at(occupied, bin_idx, True)

    for name, values in channels.items():
        acc = np.zeros(n_bins)
        cnt = np.zeros(n_bins)
        if name in median_channels:
            # Median per bin: bins are small (typically 1-2 samples), so a
            # per-bin gather is cheap enough and exact.
            buckets: dict[int, list[float]] = {}
            for b, v in zip(bin_idx, values):
                buckets.setdefault(int(b), []).append(float(v))
            col = np.full(n_bins, np.nan)
            for b, vals in buckets.items():
                col[b] = float(np.median(vals))
        else:
            np.add.at(acc, bin_idx, values)
            np.add.at(cnt, bin_idx, 1.0)
            col = np.where(cnt > 0, acc / np.maximum(cnt, 1.0), np.nan)
        out[name] = col

    max_fill_bins = int(round(max_fill_gap_s / period_s))
    filled = _forward_fill(out, occupied, max_fill_bins)
    keep = ~np.isnan(next(iter(filled.values())))
    for col in filled.values():
        keep &= ~np.isnan(col)

    stats = {
        "grid_samples": int(n_bins),
        "empty_bins": int((~occupied).sum()),
        "empty_bin_fraction": round(float((~occupied).sum() / n_bins), 6),
        "dropped_unfillable": int(n_bins - int(keep.sum())) - 0,
        "kept_samples": int(keep.sum()),
    }
    grid_t = np.arange(n_bins) * period_s
    return grid_t[keep], {k: v[keep] for k, v in filled.items()}, stats


def _forward_fill(cols: dict[str, np.ndarray], occupied: np.ndarray,
                  max_fill_bins: int) -> dict[str, np.ndarray]:
    """Forward-fill runs of empty bins no longer than ``max_fill_bins``.

    Longer holes stay NaN and are dropped: inventing 9 s of a conveyor's
    trajectory is exactly the generation this rewrite exists to remove.
    """
    out = {k: v.copy() for k, v in cols.items()}
    n = len(occupied)
    i = 0
    while i < n:
        if occupied[i]:
            i += 1
            continue
        start = i
        while i < n and not occupied[i]:
            i += 1
        run = i - start
        if run <= max_fill_bins and start > 0:
            for col in out.values():
                col[start:i] = col[start - 1]
    return out


# --------------------------------------------------------------------------
# R4 — command register despike
# --------------------------------------------------------------------------
def despike_register(
    register: np.ndarray,
    speed_rpm: np.ndarray,
    period_s: float,
    max_glitch_s: float,
    speed_still_turning_rpm: float,
) -> tuple[np.ndarray, np.ndarray, dict]:
    """Repair zero-command read glitches; keep genuine commanded stops.

    The source file contains sequences such as ``3506 -> 0 -> 3506`` spanning
    1.6 s while the measured speed never leaves 982 RPM. The motor plainly did
    not stop, so the zero is a bad register read. Left alone, each one becomes a
    full-scale step in ``setpoint_rpm`` and a fictitious 980 RPM tracking error.

    A zero-run is a glitch only if it is BOTH short and contradicted by the
    speed feedback; a real stop shows the speed decaying to zero and is kept.

    Returns ``(repaired_register, quality_flags, stats)``.
    """
    reg = register.copy()
    quality = np.full(len(reg), QUALITY_MEASURED, dtype=int)
    max_glitch_bins = max(1, int(round(max_glitch_s / period_s)))

    zeros = np.flatnonzero(reg == 0)
    n_glitch_runs = 0
    n_repaired = 0
    n_real_stops = 0

    if len(zeros):
        runs = np.split(zeros, np.flatnonzero(np.diff(zeros) != 1) + 1)
        for run in runs:
            if len(run) == 0:
                continue
            is_short = len(run) < max_glitch_bins
            still_turning = float(speed_rpm[run].max()) > speed_still_turning_rpm
            if is_short and still_turning and run[0] > 0:
                reg[run] = reg[run[0] - 1]
                quality[run] = QUALITY_REPAIRED
                n_glitch_runs += 1
                n_repaired += len(run)
            else:
                n_real_stops += 1

    return reg, quality, {
        "glitch_runs_repaired": n_glitch_runs,
        "samples_repaired": n_repaired,
        "genuine_stops_preserved": n_real_stops,
    }


# --------------------------------------------------------------------------
# Command register -> plant units
# --------------------------------------------------------------------------
def build_setpoint(register: np.ndarray, calibration: dict) -> tuple[np.ndarray, np.ndarray]:
    """Map the command register to (setpoint_rpm, commanded_voltage_v).

    The register commands VOLTAGE, not speed, and saturates at the supply rail,
    so a single linear scale cannot represent it. The anchors are the measured
    steady-state means per register level.
    """
    anchors = sorted(calibration["anchors"], key=lambda a: a["register"])
    reg_pts = np.array([float(a["register"]) for a in anchors])
    rpm_pts = np.array([float(a["speed_rpm"]) for a in anchors])
    volt_pts = np.array([float(a["voltage_v"]) for a in anchors])

    # A commanded zero is a real stop (glitches were already repaired), and it
    # is deliberately not an anchor — so map it explicitly rather than letting
    # np.interp clamp it up to the lowest anchor's 191 RPM.
    setpoint = np.interp(register, reg_pts, rpm_pts)
    cmd_voltage = np.interp(register, reg_pts, volt_pts)
    stopped = register <= 0
    setpoint[stopped] = 0.0
    cmd_voltage[stopped] = 0.0
    return setpoint, cmd_voltage


# --------------------------------------------------------------------------
# main entry point
# --------------------------------------------------------------------------
def ingest_bench_csv(
    csv_path: str,
    mapping_path: str = "Phase_1_PC_Training/configs/raw_source_mapping.yaml",
    long_csv_out: str = "Phase_1_PC_Training/data/raw/bench_rig_long.csv",
    wide_csv_out: str = "Phase_1_PC_Training/data/processed/bench_rig_wide.csv",
    report_out: str = "Phase_1_PC_Training/reports/bench_ingest_report.json",
) -> dict:
    """Read the raw acquisition CSV and write the historian's long format."""
    cfg = load_mapping(mapping_path)
    ing = cfg.get("ingestion", {})
    calib = cfg["command_calibration"]

    period_s = float(ing.get("resample_period_s", 1.0))
    max_fill_gap_s = float(ing.get("max_fill_gap_s", 5.0))
    despike_cfg = ing.get("register_despike", {}) or {}

    # Two acquisition layouts, see the module docstring. The clock differs with
    # the layout: the headerless files count elapsed "MM:SS.f" from an unknown
    # wall time (so the grid is anchored to a configured `start_time_utc`),
    # while the headered ones carry their own absolute clock and anchor to it.
    fmt = (cfg.get("source", {}) or {}).get("format", "wide_headerless")
    if fmt == "wide_headered":
        raw_t, raw_cols = _read_headered(csv_path, cfg)
        t_s, start_time = parse_absolute_iso(raw_t)
        n_wraps = 0
    elif fmt == "wide_headerless":
        raw_t, raw_cols = _read_headerless(csv_path)
        t_s, n_wraps = parse_elapsed_mm_ss(raw_t)
        start_time = datetime.fromisoformat(
            str(ing.get("start_time_utc", "2026-08-04T00:00:00+00:00"))
        )
    else:
        raise ValueError(
            f"raw_source_mapping.yaml: unknown source.format {fmt!r} "
            f"(expected 'wide_headered' or 'wide_headerless')"
        )

    if not np.all(np.diff(t_s) > 0):
        n_bad = int((np.diff(t_s) <= 0).sum())
        raise ValueError(
            f"timestamp is not strictly increasing after unwrapping "
            f"({n_bad} non-positive steps) — refusing to guess the ordering"
        )

    native_dt = np.diff(t_s)
    grid_t, cols, resample_stats = resample_uniform(
        t_s, raw_cols, period_s, max_fill_gap_s
    )

    register, quality, despike_stats = despike_register(
        cols["cmd_register"], cols["speed_rpm"], period_s,
        float(despike_cfg.get("max_glitch_s", 5.0)),
        float(despike_cfg.get("speed_still_turning_rpm", 100.0)),
    ) if despike_cfg.get("enabled", True) else (
        cols["cmd_register"], np.full(len(grid_t), QUALITY_MEASURED, int),
        {"glitch_runs_repaired": 0, "samples_repaired": 0,
         "genuine_stops_preserved": 0},
    )

    setpoint_rpm, cmd_voltage_v = build_setpoint(register, calib)

    series = {
        "speed_rpm": cols["speed_rpm"],
        "voltage_v": cols["voltage_v"],
        "current_a": cols["current_a"],
        "setpoint_rpm": setpoint_rpm,
    }
    timestamps = [
        (start_time + timedelta(seconds=float(s))).isoformat() for s in grid_t
    ]

    _write_long_csv(Path(long_csv_out), timestamps, series, quality)
    _write_wide_csv(Path(wide_csv_out), timestamps, series, register, cmd_voltage_v)

    report = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_csv": csv_path,
        "mapping": mapping_path,
        "rows_raw": len(raw_t),
        "timestamp": {
            "wraps_unwrapped": n_wraps,
            "duration_h": round(float(t_s[-1] / 3600.0), 4),
            "native_period_s": {
                "min": round(float(native_dt.min()), 3),
                "p50": round(float(np.median(native_dt)), 3),
                "p99": round(float(np.percentile(native_dt, 99)), 3),
                "max": round(float(native_dt.max()), 3),
            },
        },
        "resample": {"period_s": period_s, **resample_stats},
        "register_despike": despike_stats,
        "signals_written": sorted(series),
        "outputs": {
            "long_csv": long_csv_out,
            "wide_csv": wide_csv_out,
        },
        "channel_stats": {
            name: {
                "min": round(float(v.min()), 6),
                "p50": round(float(np.median(v)), 6),
                "max": round(float(v.max()), 6),
                "std": round(float(v.std()), 6),
                "acf1": round(_acf1(v), 6),
            }
            for name, v in series.items()
        },
    }
    Path(report_out).parent.mkdir(parents=True, exist_ok=True)
    Path(report_out).write_text(json.dumps(report, indent=2))
    return report


def ingest_bench_sources(
    csv_paths: list[str] | None = None,
    mapping_path: str = "Phase_1_PC_Training/configs/raw_source_mapping.yaml",
    long_dir: str = "Phase_1_PC_Training/data/raw",
    wide_dir: str = "Phase_1_PC_Training/data/processed",
    report_out: str = "Phase_1_PC_Training/reports/bench_ingest_report.json",
) -> dict:
    """Ingest every acquisition file as its own SEGMENT.

    Each source file becomes one long CSV, which the caller loads into the
    historian under its own ``run_id``. They are deliberately not concatenated.

    ``ai_training_data6.csv`` ends at 21:03:54 and ``ai_training_data7.csv``
    starts at 21:20:31 — 997 seconds later. Appending one to the other creates a
    single sample pair straddling that gap, and every consumer would then read
    it as real: ``derive_signals`` would emit a ``speed_delta_rpm`` of −849 RPM
    with an ``accel_rpm_s`` computed over a 997 s step, the 15-sample trailing
    current filter would mix the two runs, and the window builder would produce
    ~49 windows spanning a 16-minute hole. Keeping them apart costs one extra
    run row and removes all of that.

    When ``csv_paths`` is omitted, the list is read from
    ``raw_source_mapping.yaml: source.files``.

    Returns ``{"segments": [...], "n_segments": int, "rows_total": int}``.
    """
    cfg = load_mapping(mapping_path)
    if csv_paths is None:
        src = cfg.get("source", {}) or {}
        csv_paths = list(src.get("files") or ([src["file"]] if src.get("file") else []))
    if not csv_paths:
        raise ValueError(
            f"{mapping_path}: no source.files listed and no csv_paths given"
        )

    segments = []
    for index, path in enumerate(csv_paths):
        stem = Path(path).stem
        seg_report = ingest_bench_csv(
            csv_path=str(path),
            mapping_path=mapping_path,
            long_csv_out=str(Path(long_dir) / f"bench_rig_long_{stem}.csv"),
            wide_csv_out=str(Path(wide_dir) / f"bench_rig_wide_{stem}.csv"),
            report_out=str(Path(report_out).with_name(
                f"{Path(report_out).stem}_{stem}.json"
            )),
        )
        seg_report["segment_index"] = index
        seg_report["segment_id"] = stem
        segments.append(seg_report)

    summary = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "mapping": mapping_path,
        "n_segments": len(segments),
        "rows_total": sum(s["rows_raw"] for s in segments),
        "kept_total": sum(s["resample"]["kept_samples"] for s in segments),
        "segments": segments,
    }
    Path(report_out).parent.mkdir(parents=True, exist_ok=True)
    Path(report_out).write_text(json.dumps(summary, indent=2))
    return summary


def _acf1(x: np.ndarray) -> float:
    c = x - x.mean()
    denom = float((c * c).sum())
    if denom <= 0:
        return 0.0
    return float((c[:-1] * c[1:]).sum() / denom)


def _read_headerless(csv_path: str) -> tuple[list[str], dict[str, np.ndarray]]:
    """Read the 5-column headerless acquisition CSV.

    Column identity comes from the operator's channel legend, recorded in
    ``raw_source_mapping.yaml``; the file itself has no header. A row that does
    not have exactly 5 fields is a corrupt line, not something to interpret.
    """
    times: list[str] = []
    speed: list[float] = []
    voltage: list[float] = []
    current: list[float] = []
    register: list[float] = []

    with open(csv_path, newline="") as f:
        for lineno, row in enumerate(csv.reader(f), start=1):
            if not row or all(not c.strip() for c in row):
                continue
            if len(row) != 5:
                raise ValueError(
                    f"{csv_path}:{lineno}: expected 5 columns, got {len(row)}"
                )
            if lineno == 1 and not row[1].strip().replace(".", "", 1).isdigit():
                continue                      # tolerate an accidental header row
            times.append(row[0])
            speed.append(float(row[1]))
            voltage.append(float(row[2]))
            current.append(float(row[3]))
            register.append(float(row[4]))

    if not times:
        raise ValueError(f"{csv_path}: no data rows")

    return times, {
        "speed_rpm": np.array(speed),
        "voltage_v": np.array(voltage),
        "current_a": np.array(current),
        "cmd_register": np.array(register),
    }


#: Channels the rest of this module needs in order to do its job. A file that
#: cannot supply all four cannot be calibrated or despiked, so a missing one is
#: a configuration error rather than something to work around.
_REQUIRED_CHANNELS = ("speed_rpm", "voltage_v", "current_a", "cmd_register")


def _read_headered(csv_path: str, cfg: dict) -> tuple[list[str], dict[str, np.ndarray]]:
    """Read a headered acquisition CSV, renaming columns via the mapping.

    Column identity comes from the header name, looked up in
    ``raw_column_mapping``. A mapped ``canonical_name: null`` means the column
    is deliberately not ingested — that is how ``INA_W`` is excluded, since it
    equals ``INA_V * INA_A`` exactly and would otherwise smuggle a third copy
    of the same information into the feature set.

    An unrecognised header is an error, not a column to guess at: silently
    ignoring one is how a renamed channel becomes a silently-missing feature.
    """
    source = cfg.get("source", {}) or {}
    column_map = cfg.get("raw_column_mapping", {}) or {}
    time_column = source.get("time_column", "Time")
    expected_n = source.get("n_columns")

    with open(csv_path, newline="") as f:
        reader = csv.reader(f)
        try:
            header = [h.strip() for h in next(reader)]
        except StopIteration:
            raise ValueError(f"{csv_path}: file is empty") from None

        if expected_n is not None and len(header) != int(expected_n):
            raise ValueError(
                f"{csv_path}: expected {expected_n} columns, header has {len(header)}"
            )

        unknown = [h for h in header if h not in column_map]
        if unknown:
            raise ValueError(
                f"{csv_path}: header columns {unknown} are absent from "
                f"raw_source_mapping.yaml: raw_column_mapping — refusing to "
                f"guess what they are"
            )
        if time_column not in header:
            raise ValueError(f"{csv_path}: time column {time_column!r} not in header")

        # Column index -> canonical name, skipping the time base and any column
        # explicitly mapped to null.
        keep: dict[int, str] = {}
        for i, name in enumerate(header):
            if name == time_column:
                continue
            canonical = (column_map.get(name) or {}).get("canonical_name")
            if canonical:
                keep[i] = canonical

        time_idx = header.index(time_column)
        times: list[str] = []
        cols: dict[str, list[float]] = {c: [] for c in keep.values()}

        for lineno, row in enumerate(reader, start=2):
            if not row or all(not c.strip() for c in row):
                continue
            if len(row) != len(header):
                raise ValueError(
                    f"{csv_path}:{lineno}: expected {len(header)} columns, "
                    f"got {len(row)}"
                )
            times.append(row[time_idx])
            for i, canonical in keep.items():
                cols[canonical].append(float(row[i]))

    if not times:
        raise ValueError(f"{csv_path}: no data rows")

    missing = [c for c in _REQUIRED_CHANNELS if c not in cols]
    if missing:
        raise ValueError(
            f"{csv_path}: mapping does not supply required channels {missing}"
        )

    return times, {name: np.array(vals) for name, vals in cols.items()}


def _write_long_csv(path: Path, timestamps: list[str],
                    series: dict[str, np.ndarray], quality: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["timestamp", "tag", "value", "quality", "source_method"])
        for name, values in series.items():
            tag = _TAGS[name]
            # setpoint_rpm inherits the repaired-register quality flag; the
            # measured channels are untouched by the despike.
            q = quality if name == "setpoint_rpm" else None
            method = ("command_register_calibrated_lookup"
                      if name == "setpoint_rpm" else "bench_rig_acquisition")
            for i, ts in enumerate(timestamps):
                writer.writerow([
                    ts, tag, f"{values[i]:.6f}",
                    int(q[i]) if q is not None else QUALITY_MEASURED, method,
                ])


def _write_wide_csv(path: Path, timestamps: list[str], series: dict[str, np.ndarray],
                    register: np.ndarray, cmd_voltage: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    names = sorted(series)
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["timestamp", *names, "cmd_register", "cmd_voltage_v"])
        for i, ts in enumerate(timestamps):
            writer.writerow([
                ts, *(f"{series[n][i]:.6f}" for n in names),
                f"{register[i]:.0f}", f"{cmd_voltage[i]:.4f}",
            ])


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ingest the real bench-rig acquisition CSV(s) into long format"
    )
    parser.add_argument("--csv", nargs="*", default=None,
                        help="Raw acquisition CSV(s). Omit to use "
                             "raw_source_mapping.yaml: source.files")
    parser.add_argument(
        "--mapping",
        default="Phase_1_PC_Training/configs/raw_source_mapping.yaml",
    )
    parser.add_argument("--long-out", default=None,
                        help="Single-file mode only; multi-file writes "
                             "bench_rig_long_<stem>.csv per segment")
    parser.add_argument("--wide-out", default=None)
    parser.add_argument("--report",
                        default="Phase_1_PC_Training/reports/bench_ingest_report.json")
    args = parser.parse_args()

    # A single --csv with explicit output paths keeps the old one-file
    # behaviour; anything else goes through the segmented path.
    if args.csv and len(args.csv) == 1 and (args.long_out or args.wide_out):
        report = ingest_bench_csv(
            csv_path=args.csv[0],
            mapping_path=args.mapping,
            long_csv_out=args.long_out
            or "Phase_1_PC_Training/data/raw/bench_rig_long.csv",
            wide_csv_out=args.wide_out
            or "Phase_1_PC_Training/data/processed/bench_rig_wide.csv",
            report_out=args.report,
        )
    else:
        report = ingest_bench_sources(
            csv_paths=args.csv or None,
            mapping_path=args.mapping,
            report_out=args.report,
        )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
