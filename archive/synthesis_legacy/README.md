# archive/synthesis_legacy/

**Archived 2026-08-04. Do not import from here.**

## What this is

`synthesize_dataset.py` (705 lines) generated the Phase 1 training time series
from a plant model whose constants lived in
`system_parameters.yaml: simulation:`. It produced the trajectories, the
setpoint schedule and 15 labelled fault episodes.

## Why it existed

The acquisition file available on 2026-07-28 (`synthetic_ai_data.csv`,
50 000 rows) had **no temporal structure** — lag-{1,2,5,10,25,50}
autocorrelation peaked at |r| = 0.0176 across all eight channels. Every row was
an independent draw.

Both consumers of that data learn transition structure (the LSTM reconstructs a
50-step window; the identification step fits `x[k+1] = A x[k] + B u[k]`), so on
that file the optimal solution for both was the constant mean. They would have
trained, converged, exported and passed every test having learned nothing.
Generating the trajectories from a written-down plant model was the honest way
to proceed, with the raw file authorising only the signal schema and the
engineering ranges.

## Why it is archived

`ai_training_data4.csv` (42 815 rows, 7.70 h) has real dynamics:

| Channel | acf(1) | acf(10) | acf(100) |
|---|---|---|---|
| `speed_rpm` | 0.9986 | 0.9915 | 0.9673 |
| `voltage_v` | 0.9900 | 0.9825 | 0.9582 |
| `cmd_register` | 0.9711 | 0.9063 | 0.8059 |

The precondition for generating data no longer holds, so the pipeline now
ingests the real file via
`Phase_1_PC_Training/preprocessing/ingest_bench_csv.py`.

## What replaced it

| Removed | Replacement |
|---|---|
| generated trajectories | `preprocessing/ingest_bench_csv.py` — real CSV → historian long format |
| `system_parameters.yaml: simulation:` | deleted; dynamics are identified from data by `identification/identify_plant.py` |
| `raw_source_mapping.yaml: synthesis:` | deleted; replaced by `command_calibration:` + `ingestion:` measured from the file |
| 15 injected fault episodes used for training | fault injection survives **only** in `evaluation/evaluate_anomaly_detector.py`, applied to the real held-out baseline at scoring time and reported as synthetic validation (DECISION_LOG.md [2026-08-04], Q1) |

## If you need to restore it

You would need to restore `system_parameters.yaml: simulation:` (see the
commented block at the foot of that file for what it contained) and the
`synthesis:` block of `raw_source_mapping.yaml`. Before doing so, re-run
`preprocessing/profile_raw_source.py` on the current acquisition file: if it
certifies the file as temporally structured, generation is not warranted.
