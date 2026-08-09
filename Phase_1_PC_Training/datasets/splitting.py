"""Split assignment and gap-aware windowing, shared by builder and evaluators.

[2026-08-08] Extracted so that ``build_lstm_dataset``, ``inject_eval_faults``
and ``evaluate_anomaly_detector`` cannot disagree about which rows are the test
split. Until now they agreed only by convention: the builder wrote
``val_end_idx`` and the other two recomputed the boundary themselves from
``test_frac``. That works exactly as long as the split is one contiguous tail,
and silently produces nonsense the moment it is not.

Two things forced a change on the 2026-08-07 acquisition:

**Gaps.** ``ai_training_data7.csv`` contains a 212-second hole, and the two
acquisition files are 16.6 minutes apart. A sliding window laid across the
whole frame would span those holes and present the model with a 50-step
"trajectory" that never happened.

**A monotonic ramp.** Both files sweep the command register from 2780 to 3200
and never step back down. A contiguous 70/15/15 tail split therefore trains on
115-600 RPM and tests on 830-993 RPM: the test set contains no operating point
the training set covers, and the reported score measures extrapolation rather
than detection. A blocked split cuts the run into blocks and cycles whole
blocks through train/val/test, so every split spans the full operating range.

The blocked strategy is already the established remedy on this rig for the
identification step — see ``identify_plant._split_mask`` and DECISION_LOG
[2026-08-04]. What is different for a *sequence* model is that windows overlap,
so whole blocks alone are not enough: rows within one window length of a split
boundary would appear in windows on both sides. ``purge`` drops that many rows
at the start of every run, which removes the overlap entirely.

Honest limitation: purging removes shared *rows*, not correlation. With speed
acf(1) = 0.9995, a validation window near a boundary is still statistically
close to the training data on the other side of it. A blocked split therefore
reports a mildly optimistic score compared with a held-out future run, and the
temporal strategy remains available for exactly that comparison
(``split.strategy: temporal``). What it buys in exchange is a validation set
that covers the operating range at all, which the temporal split on this data
does not.
"""

from __future__ import annotations

import numpy as np

TRAIN, VAL, TEST = 0, 1, 2
PURGED = -1

SPLIT_CODES = {"train": TRAIN, "val": VAL, "test": TEST}
SPLIT_NAMES = {TRAIN: "train", VAL: "val", TEST: "test", PURGED: "purged"}

#: Blocks per repeating train/val/test cycle. 20 makes a 70/15/15 request land
#: exactly on 14/3/3 whole blocks, so no split is silently rounded away.
DEFAULT_CYCLE_BLOCKS = 20


def segment_ids(timestamps: np.ndarray, max_gap_s: float) -> np.ndarray:
    """Label each row with a contiguous-acquisition id.

    A new segment starts wherever the sample spacing exceeds ``max_gap_s``.
    Windows and transition pairs must never span a segment boundary — that is
    the whole reason this exists.
    """
    import pandas as pd

    if len(timestamps) == 0:
        return np.zeros(0, dtype=int)

    # via pandas with utc=True: the historian writes tz-aware ISO timestamps,
    # which numpy cannot represent as datetime64 without warning and dropping
    # the offset.
    #
    # Spacing is taken with `.diff().dt.total_seconds()` rather than by casting
    # to int64 and dividing. pandas 2 preserves the column's own resolution, so
    # this data arrives as datetime64[US]: an int64 cast yields MICROseconds,
    # and a hard-coded /1e9 turned the 997-second inter-file gap into 0.997 s.
    # Every gap then fell under the threshold and the whole series looked like
    # one contiguous segment — silently disabling the gap protection this
    # module exists to provide.
    raw = pd.Series(np.asarray(timestamps))
    # `format="ISO8601"` only for strings: a series may mix "…T00:00:00Z" with
    # "…T00:00:00.208000", and pandas otherwise locks onto the format of the
    # first element and rejects the rest.
    stamps = (
        pd.to_datetime(raw, utc=True)
        if pd.api.types.is_datetime64_any_dtype(raw)
        else pd.to_datetime(raw, utc=True, format="ISO8601")
    )
    gaps = stamps.diff().dt.total_seconds().to_numpy()[1:]
    breaks = np.concatenate([[0], (gaps > max_gap_s).astype(int)])
    return np.cumsum(breaks)


def temporal_split_codes(n: int, train_frac: float, val_frac: float) -> np.ndarray:
    """Contiguous train | val | test, in time order. The original behaviour."""
    codes = np.full(n, TEST, dtype=int)
    train_end = int(n * train_frac)
    val_end = train_end + int(n * val_frac)
    codes[:train_end] = TRAIN
    codes[train_end:val_end] = VAL
    return codes


def blocked_split_codes(
    n: int,
    train_frac: float,
    val_frac: float,
    test_frac: float,
    n_blocks: int,
    cycle_blocks: int = DEFAULT_CYCLE_BLOCKS,
) -> np.ndarray:
    """Cut the run into ``n_blocks`` blocks and cycle them through the splits.

    Within each cycle the order is train..., val..., test..., so a cycle
    contributes exactly two internal boundaries no matter how long it is. The
    cycle then repeats down the run, which is what spreads every split across
    the whole operating range.
    """
    if n_blocks < cycle_blocks:
        raise ValueError(
            f"n_blocks ({n_blocks}) must be at least one full cycle "
            f"({cycle_blocks}) or a split would never be assigned"
        )

    total = train_frac + val_frac + test_frac
    n_val = max(1, int(round(cycle_blocks * val_frac / total)))
    n_test = max(1, int(round(cycle_blocks * test_frac / total)))
    n_train = cycle_blocks - n_val - n_test
    if n_train < 1:
        raise ValueError(
            f"split fractions leave no training blocks in a {cycle_blocks}-block cycle"
        )

    pattern = np.array([TRAIN] * n_train + [VAL] * n_val + [TEST] * n_test, dtype=int)

    # Equal-width blocks over row index; the last block absorbs the remainder.
    block_id = np.minimum(np.arange(n) * n_blocks // max(n, 1), n_blocks - 1)
    return pattern[block_id % cycle_blocks]


def purge_run_starts(codes: np.ndarray, seg_ids: np.ndarray,
                     purge: int) -> np.ndarray:
    """Mark the first ``purge`` rows of every run as ``PURGED``.

    A run is a maximal stretch of rows sharing both a split code and a segment
    id. Dropping its opening rows guarantees that no window built inside the run
    reaches back across the boundary into the neighbouring split, which is what
    makes overlapping windows safe to split blockwise at all.
    """
    if purge <= 0:
        return codes.copy()
    out = codes.copy()
    for start, stop in _runs(codes, seg_ids):
        out[start:min(start + purge, stop)] = PURGED
    return out


def _runs(codes: np.ndarray, seg_ids: np.ndarray) -> list[tuple[int, int]]:
    """Maximal [start, stop) stretches sharing a split code and a segment id."""
    n = len(codes)
    if n == 0:
        return []
    change = (np.diff(codes) != 0) | (np.diff(seg_ids) != 0)
    edges = np.concatenate([[0], np.flatnonzero(change) + 1, [n]])
    return [(int(a), int(b)) for a, b in zip(edges[:-1], edges[1:])]


def split_runs(codes: np.ndarray, seg_ids: np.ndarray,
               want: int) -> list[tuple[int, int]]:
    """Every [start, stop) run belonging to split ``want``."""
    return [(a, b) for a, b in _runs(codes, seg_ids) if codes[a] == want]


def windows_from_runs(
    data: np.ndarray,
    runs: list[tuple[int, int]],
    window_size: int,
    stride: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Slide windows inside each run only.

    Returns ``(windows, start_rows)`` where ``start_rows[i]`` is the row index
    of ``windows[i]``'s first sample in the FULL series. The evaluator needs
    those indices to line each window up with its ground-truth label; deriving
    them from a single offset only works while the split is contiguous.
    """
    n_features = data.shape[1]
    chunks: list[np.ndarray] = []
    starts: list[int] = []

    for run_start, run_stop in runs:
        length = run_stop - run_start
        if length < window_size:
            continue
        for i in range(0, length - window_size + 1, stride):
            s = run_start + i
            chunks.append(data[s:s + window_size])
            starts.append(s)

    if not chunks:
        return (np.empty((0, window_size, n_features), dtype=np.float32),
                np.empty(0, dtype=int))
    return (np.stack(chunks).astype(np.float32), np.asarray(starts, dtype=int))


def summarise(codes: np.ndarray, seg_ids: np.ndarray) -> dict:
    """Row and run counts per split, for the build report."""
    out: dict = {"n_rows": int(len(codes)), "n_segments": int(len(set(seg_ids.tolist())))}
    for code, name in SPLIT_NAMES.items():
        rows = int((codes == code).sum())
        out[name] = {"rows": rows, "runs": len(split_runs(codes, seg_ids, code))}
    return out
