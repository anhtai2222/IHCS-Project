"""Profile a raw acquisition CSV before it is allowed to become training data.

This is the *first* step of the raw-source ingestion chain. It does not produce
training data. Its only job is to answer, from the raw file itself:

  * which columns exist and what their engineering ranges are,
  * which columns are dead (zero variance) and must not become model features,
  * which columns are algebraically redundant (e.g. ``INA_mW == INA_V*INA_mA``),
  * whether the file carries any usable *temporal* structure at all.

That last check matters. An LSTM anomaly model and a state-space plant
identification both learn `x[k] -> x[k+1]` structure. If the source file is
i.i.d. noise there is nothing to learn, and both would silently produce a model
whose only skill is predicting the mean. So the profile explicitly reports
lag-1..lag-N autocorrelation per numeric column and flags the file as
``temporally_structured: false`` when every column is indistinguishable from
white noise.

This module is the gate that decided both of the last two dataset strategies,
and it is deliberately kept:

  * 2026-07-28 — it REFUSED `synthetic_ai_data.csv` (|autocorr| <= 0.0176 at
    every lag on every channel), which is why trajectories were generated.
  * 2026-08-04 — it CERTIFIED `ai_training_data4.csv` (speed acf(1) = 0.9986),
    which is why generation was removed and the real file is now ingested
    directly by ``ingest_bench_csv.py``.

Run it on any new acquisition file before trusting that file for training.

See DATASET_ISSUES.md and DECISION_LOG.md [2026-07-28] and [2026-08-04].
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

# A column whose |lag-k autocorrelation| never exceeds the tolerance for any lag
# in AUTOCORR_LAGS is treated as having no exploitable temporal structure.
#
# The tolerance is the larger of two bounds, because either one alone is wrong:
#
#   * a *statistical* bound, 4/sqrt(n) — roughly the 4-sigma band of the
#     sampling distribution of r under the null. Needed at small n, where a pure
#     noise column can easily show |r| = 0.07 by chance. (4 rather than 3 sigma
#     because every column is tested at several lags, so the per-column false
#     positive rate compounds.)
#   * a *practical* floor — at n = 50_000 the statistical bound falls to 0.018,
#     and a correlation that small is detectable but worthless: r = 0.018 means
#     the previous sample explains 0.03% of the next one's variance. Calling
#     that "structure" would let a noise file pass as trainable, which is
#     precisely the failure this module exists to prevent.
WHITE_NOISE_AUTOCORR_FLOOR = 0.05
AUTOCORR_LAGS = (1, 2, 5, 10, 25, 50)


def white_noise_tolerance(n: int) -> float:
    """Autocorrelation below which a column of ``n`` samples is called noise."""
    if n <= 1:
        return WHITE_NOISE_AUTOCORR_FLOOR
    return max(WHITE_NOISE_AUTOCORR_FLOOR, 4.0 / np.sqrt(n))

# Two columns are reported as algebraically redundant when the relative error of
# the candidate identity stays below this for (almost) every row.
IDENTITY_REL_TOL = 0.02


def profile_raw_csv(
    csv_path: str | Path,
    mapping_path: str | Path | None = None,
    output_json: str | Path = "Phase_1_PC_Training/reports/raw_feature_profile.json",
    output_md: str | Path | None = "Phase_1_PC_Training/reports/raw_feature_profile.md",
    time_column: str = "Time",
    headerless_columns: list[str] | None = None,
) -> dict:
    """Profile ``csv_path`` and write the JSON (and optional Markdown) report.

    Two input shapes are supported. A CSV with a header row is read as-is and
    must contain ``time_column``. A HEADERLESS file (which is what the bench rig
    writes — see raw_source_mapping.yaml ``format: wide_headerless``) needs
    ``headerless_columns``, since column identity then comes from the operator's
    channel legend rather than from the file.
    """
    csv_path = Path(csv_path)

    if headerless_columns is not None:
        df = pd.read_csv(csv_path, header=None, names=headerless_columns)
        time_column = headerless_columns[0]
    else:
        df = pd.read_csv(csv_path)

    if time_column not in df.columns:
        raise ValueError(
            f"Time column {time_column!r} not found in {csv_path} "
            f"(columns: {list(df.columns)}). If this file has no header row, "
            f"pass headerless_columns=[...] (see raw_source_mapping.yaml)."
        )

    timing = _profile_timing(df[time_column])
    numeric_cols = [c for c in df.columns if c != time_column]

    columns: dict[str, dict] = {}
    for col in numeric_cols:
        series = pd.to_numeric(df[col], errors="coerce")
        columns[col] = _profile_column(series)

    identities = _detect_identities(df, numeric_cols)
    structured = any(c["temporally_structured"] for c in columns.values())

    profile = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_file": str(csv_path),
        "n_rows": int(len(df)),
        "time_column": time_column,
        "timing": timing,
        "columns": columns,
        "algebraic_identities": identities,
        "dead_columns": sorted(k for k, v in columns.items() if v["is_dead"]),
        "temporally_structured": bool(structured),
        "usable_as_training_timeseries": bool(structured),
        "notes": _notes(structured, columns, identities),
    }

    if mapping_path is not None:
        profile["canonical_mapping"] = _apply_mapping(profile, mapping_path)

    out_json = Path(output_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(profile, indent=2))

    if output_md is not None:
        _write_markdown(Path(output_md), profile)

    print(
        f"Profiled {csv_path.name}: {profile['n_rows']} rows, "
        f"{len(numeric_cols)} numeric columns, "
        f"dead={profile['dead_columns']}, "
        f"temporally_structured={profile['temporally_structured']}"
    )
    return profile


# ----------------------------------------------------------------------
# Column / timing profiling
# ----------------------------------------------------------------------

def _profile_column(series: pd.Series) -> dict:
    values = series.to_numpy(dtype=float)
    finite = values[np.isfinite(values)]

    if finite.size == 0:
        return {
            "count": 0, "n_null": int(len(values)), "is_dead": True,
            "temporally_structured": False, "autocorr": {},
        }

    std = float(finite.std())
    is_dead = std == 0.0
    autocorr = {} if is_dead else _autocorrelations(finite)
    max_abs_ac = max((abs(v) for v in autocorr.values()), default=0.0)

    tolerance = white_noise_tolerance(int(finite.size))
    unique = np.unique(finite)
    profile = {
        "count": int(finite.size),
        "n_null": int(len(values) - finite.size),
        "min": float(finite.min()),
        "max": float(finite.max()),
        "mean": float(finite.mean()),
        "std": std,
        "p01": float(np.percentile(finite, 1)),
        "p25": float(np.percentile(finite, 25)),
        "p50": float(np.percentile(finite, 50)),
        "p75": float(np.percentile(finite, 75)),
        "p99": float(np.percentile(finite, 99)),
        "n_unique": int(unique.size),
        "is_dead": is_dead,
        "autocorr": autocorr,
        "max_abs_autocorr": max_abs_ac,
        "white_noise_tolerance": tolerance,
        "temporally_structured": bool(max_abs_ac > tolerance),
    }

    # A low-cardinality column is a command/level register — record the levels so
    # the synthesizer can replay the *same* discrete setpoint alphabet.
    if unique.size <= 16:
        profile["discrete_levels"] = [float(v) for v in unique]

    return profile


def _autocorrelations(x: np.ndarray) -> dict[str, float]:
    """Pearson autocorrelation of ``x`` at each lag in ``AUTOCORR_LAGS``."""
    centred = x - x.mean()
    denom = float((centred ** 2).sum())
    result: dict[str, float] = {}
    for lag in AUTOCORR_LAGS:
        if lag >= centred.size or denom == 0.0:
            continue
        num = float((centred[:-lag] * centred[lag:]).sum())
        result[f"lag_{lag}"] = num / denom
    return result


#: An elapsed "MM:SS.f" clock, e.g. "45:44.2". Matched BEFORE handing anything
#: to pandas: dateutil happily parses "45:44.2" as a wall-clock time and returns
#: plausible-looking nonsense (a 36 s median dt on a 0.6 s logger), which is far
#: worse than failing outright.
_ELAPSED_MM_SS_RE = r"^\s*\d{1,3}:\d{1,2}(\.\d+)?\s*$"


def _profile_timing(time_series: pd.Series) -> dict:
    as_text = time_series.astype(str)
    is_elapsed = as_text.str.match(_ELAPSED_MM_SS_RE).mean() > 0.95

    if is_elapsed:
        # The bench rig logs an ELAPSED clock that rolls over every 60 minutes,
        # so it needs unwrapping before any dt is meaningful — a raw parse runs
        # backwards once per hour. Reuse the ingester's parser rather than
        # restating the rule here.
        from Phase_1_PC_Training.preprocessing.ingest_bench_csv import (
            parse_elapsed_mm_ss,
        )
        try:
            secs, n_wraps = parse_elapsed_mm_ss(as_text.tolist())
        except (ValueError, IndexError):
            return {"parsed": False}
        deltas = pd.Series(np.diff(secs))
        if deltas.empty:
            return {"parsed": False}
        median_dt = float(deltas.median())
        return {
            "parsed": True,
            "format": "elapsed_mm_ss_f",
            "wraps_unwrapped": n_wraps,
            "start_s": 0.0,
            "end_s": float(secs[-1]),
            "duration_s": float(secs[-1]),
            "median_dt_s": median_dt,
            "min_dt_s": float(deltas.min()),
            "max_dt_s": float(deltas.max()),
            "dt_std_s": float(deltas.std()),
            "is_uniform": bool(deltas.std() < 1e-6),
            "implied_rate_hz": float(1.0 / median_dt) if median_dt > 0 else None,
        }

    ts = pd.to_datetime(time_series, errors="coerce")
    deltas = ts.diff().dt.total_seconds().dropna()
    if deltas.empty:
        return {"parsed": False}

    median_dt = float(deltas.median())
    return {
        "parsed": True,
        "start_utc": str(ts.iloc[0]),
        "end_utc": str(ts.iloc[-1]),
        "duration_s": float((ts.iloc[-1] - ts.iloc[0]).total_seconds()),
        "median_dt_s": median_dt,
        "min_dt_s": float(deltas.min()),
        "max_dt_s": float(deltas.max()),
        "dt_std_s": float(deltas.std()),
        "is_uniform": bool(deltas.std() < 1e-6),
        "implied_rate_hz": float(1.0 / median_dt) if median_dt > 0 else None,
    }


def _detect_identities(df: pd.DataFrame, cols: list[str]) -> list[dict]:
    """Find columns that are (near-)exactly a product of two other columns.

    Only the product form is checked — it is the one that matters for power
    meters, where P = V*I makes the third channel non-independent. A redundant
    channel must not be counted as an independent model input.
    """
    found: list[dict] = []
    numeric = {c: pd.to_numeric(df[c], errors="coerce").to_numpy(dtype=float) for c in cols}

    for target in cols:
        y = numeric[target]
        if not np.isfinite(y).any() or np.nanstd(y) == 0.0:
            continue
        for a in cols:
            for b in cols:
                if len({target, a, b}) != 3 or a >= b:
                    continue
                pred = numeric[a] * numeric[b]
                mask = np.isfinite(pred) & np.isfinite(y) & (np.abs(y) > 1e-9)
                if mask.sum() < 0.5 * len(y):
                    continue
                rel_err = np.abs(pred[mask] - y[mask]) / np.abs(y[mask])
                if float(np.median(rel_err)) < IDENTITY_REL_TOL:
                    found.append({
                        "target": target,
                        "form": f"{a} * {b}",
                        "median_rel_error": float(np.median(rel_err)),
                        "p99_rel_error": float(np.percentile(rel_err, 99)),
                        "implication": (
                            f"{target} is not an independent channel; it is "
                            f"reproducible from {a} and {b}."
                        ),
                    })
    return found


def _notes(structured: bool, columns: dict, identities: list[dict]) -> list[str]:
    notes: list[str] = []
    if not structured:
        notes.append(
            "NO column shows lag autocorrelation above the white-noise band. The "
            "file records independent per-row draws, not a trajectory. It is "
            "usable as a FEATURE SCHEMA and RANGE reference only — training an "
            "LSTM or identifying a state-space plant directly on it would fit "
            "noise. See DATASET_ISSUES.md [2026-07-28]."
        )
    dead = [k for k, v in columns.items() if v["is_dead"]]
    if dead:
        notes.append(
            f"Zero-variance columns {dead} carry no information and are excluded "
            "from the model feature set."
        )
    for ident in identities:
        notes.append(f"{ident['target']} = {ident['form']} ({ident['implication']})")
    return notes


def _apply_mapping(profile: dict, mapping_path: str | Path) -> dict:
    """Attach canonical-signal names + scaled ranges using raw_source_mapping.yaml."""
    with open(mapping_path) as f:
        cfg = yaml.safe_load(f) or {}

    result: dict[str, dict] = {}
    for raw_col, spec in (cfg.get("raw_column_mapping") or {}).items():
        col = profile["columns"].get(raw_col)
        if col is None or col.get("count", 0) == 0:
            continue
        scale = float(spec.get("scale", 1.0))
        offset = float(spec.get("offset", 0.0))
        entry = {
            "canonical_name": spec.get("canonical_name"),
            "role": spec.get("role"),
            "unit": spec.get("unit"),
            "scale": scale,
            "offset": offset,
            "is_dead": col["is_dead"],
        }
        if not col["is_dead"]:
            entry["scaled_min"] = col["min"] * scale + offset
            entry["scaled_max"] = col["max"] * scale + offset
            entry["scaled_mean"] = col["mean"] * scale + offset
            entry["scaled_p50"] = col["p50"] * scale + offset
            if "discrete_levels" in col:
                entry["scaled_discrete_levels"] = [
                    v * scale + offset for v in col["discrete_levels"]
                ]
        result[raw_col] = entry
    return result


# ----------------------------------------------------------------------
# Markdown report
# ----------------------------------------------------------------------

def _write_markdown(path: Path, profile: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    t = profile["timing"]

    lines = [
        "# Raw Acquisition Source Profile",
        "",
        f"_Generated: {profile['created_at_utc']}_",
        "",
        f"- **Source**: `{profile['source_file']}`",
        f"- **Rows**: {profile['n_rows']:,}",
    ]
    if t.get("parsed"):
        if t.get("format") == "elapsed_mm_ss_f":
            span = (
                f"- **Span**: 0 → {t['end_s']:.1f} s elapsed "
                f"({t['duration_s'] / 3600:.2f} h), "
                f"{t['wraps_unwrapped']} hour rollover(s) unwrapped"
            )
        else:
            span = (
                f"- **Span**: {t['start_utc']} → {t['end_utc']} "
                f"({t['duration_s'] / 3600:.2f} h)"
            )
        lines += [
            span,
            f"- **Sample period**: {t['median_dt_s']:.3f} s median "
            f"({t['implied_rate_hz']:.4f} Hz), uniform={t['is_uniform']}"
            + (f", min {t['min_dt_s']:.2f} s / max {t['max_dt_s']:.2f} s"
               if not t["is_uniform"] else ""),
        ]
    lines += [
        f"- **Temporally structured**: **{profile['temporally_structured']}**",
        f"- **Usable directly as training time series**: "
        f"**{profile['usable_as_training_timeseries']}**",
        "",
        "## Per-column statistics",
        "",
        "| Column | min | max | mean | std | unique | max\\|autocorr\\| | verdict |",
        "|--------|-----|-----|------|-----|--------|----------------|---------|",
    ]

    for name, c in profile["columns"].items():
        if c.get("count", 0) == 0:
            lines.append(f"| `{name}` | — | — | — | — | 0 | — | empty |")
            continue
        if c["is_dead"]:
            verdict = "**dead** (zero variance)"
        elif c["temporally_structured"]:
            verdict = "structured"
        else:
            verdict = "white noise"
        lines.append(
            f"| `{name}` | {c['min']:.4g} | {c['max']:.4g} | {c['mean']:.4g} | "
            f"{c['std']:.4g} | {c['n_unique']} | {c['max_abs_autocorr']:.4f} | "
            f"{verdict} |"
        )

    discrete = {k: v["discrete_levels"] for k, v in profile["columns"].items()
                if "discrete_levels" in v and not v["is_dead"]}
    if discrete:
        lines += ["", "## Discrete command levels", ""]
        for name, levels in discrete.items():
            pretty = ", ".join(f"{v:g}" for v in levels)
            lines.append(f"- `{name}`: {pretty}")

    if profile["algebraic_identities"]:
        lines += ["", "## Algebraic identities (redundant channels)", ""]
        for ident in profile["algebraic_identities"]:
            lines.append(
                f"- `{ident['target']} ≈ {ident['form']}` — median relative "
                f"error {ident['median_rel_error']:.2%}. {ident['implication']}"
            )

    if profile.get("canonical_mapping"):
        lines += [
            "", "## Canonical mapping (engineering units)", "",
            "| Raw | Canonical | Role | Unit | Scaled min | Scaled max |",
            "|-----|-----------|------|------|-----------|-----------|",
        ]
        for raw, m in profile["canonical_mapping"].items():
            if m["is_dead"]:
                lines.append(
                    f"| `{raw}` | {m['canonical_name']} | {m['role']} | "
                    f"{m['unit']} | — | — (dead) |"
                )
            else:
                lines.append(
                    f"| `{raw}` | {m['canonical_name']} | {m['role']} | "
                    f"{m['unit']} | {m['scaled_min']:.4g} | {m['scaled_max']:.4g} |"
                )

    if profile["notes"]:
        lines += ["", "## Findings", ""]
        lines += [f"{i}. {n}" for i, n in enumerate(profile["notes"], 1)]

    lines += [
        "",
        "---",
        "",
        "_Regenerated by `Phase_1_PC_Training/preprocessing/profile_raw_source.py`"
        " — do not edit by hand._",
        "",
    ]
    path.write_text("\n".join(lines))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Profile a wide-format raw acquisition CSV."
    )
    parser.add_argument("--input", required=True, help="Raw wide CSV path")
    parser.add_argument(
        "--mapping",
        default="Phase_1_PC_Training/configs/raw_source_mapping.yaml",
    )
    parser.add_argument(
        "--output-json",
        default="Phase_1_PC_Training/reports/raw_feature_profile.json",
    )
    parser.add_argument(
        "--output-md",
        default="Phase_1_PC_Training/reports/raw_feature_profile.md",
    )
    parser.add_argument("--time-column", default="Time")
    parser.add_argument(
        "--headerless-columns", default=None,
        help="Comma-separated column names for a file with no header row, "
             "e.g. 't_raw,speed_rpm,voltage_v,current_a,cmd_register'. "
             "The first name is taken as the time column.",
    )
    args = parser.parse_args()

    headerless = (
        [c.strip() for c in args.headerless_columns.split(",")]
        if args.headerless_columns else None
    )
    profile_raw_csv(
        headerless_columns=headerless,
        csv_path=args.input,
        mapping_path=args.mapping if Path(args.mapping).exists() else None,
        output_json=args.output_json,
        output_md=args.output_md,
        time_column=args.time_column,
    )


if __name__ == "__main__":
    main()
