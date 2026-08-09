# Task 018 — Bench-rig dataset build and model training

**Status**: Complete (2026-07-28)
**Depends on**: Task 017 (MPC migration, M0–M5 software-complete)

## Objective

Turn the supplied raw acquisition file (`synthetic_ai_data.csv` — INA219 power
monitor + PLC D-registers) into a trained, exported, verified Raspberry Pi
artifact: `.onnx` anomaly model + MPC plant model + configs.

## Constraints given

1. The raw file supplies the **features only**; additional data is generated
   from it.
2. Any signal added must be a **defined, computed or inferred** quantity.
   Nothing may be invented that would require a sensor the rig does not have.
3. Deliverable is the model files.

## What the raw file actually contains

| Column | Verdict |
|--------|---------|
| `INA_V` | bus voltage, 0–14 V |
| `INA_mA` | shunt current, 20–250 mA |
| `INA_mW` | **redundant** — equals `INA_V * INA_mA` (0.26% median error) |
| `D4`, `D5`, `D6` | **dead** — constant 0 across all 50 000 rows |
| `D120` | encoder feedback, 213–659 RPM |
| `D8116` | 12-bit speed command, 6 discrete levels |

**Critical finding**: every channel is white noise. Lag-{1,2,5,10,25,50}
autocorrelation peaks at |r| = 0.0176. The file is not a trajectory, so it
cannot train an LSTM or identify a state-space plant. See
DATASET_ISSUES.md [2026-07-28].

## Approach

Split what the file *can* authorise from what it cannot:

* **From the file** — signal schema, engineering ranges, the discrete setpoint
  alphabet, the 1 Hz sampling period, dead/redundant channel identification.
* **Generated** — the trajectories, from a documented plant model whose
  constants live in `system_parameters.yaml: simulation`.

## Steps executed

1. `preprocessing/profile_raw_source.py` — profile the raw wide CSV; gate that
   refuses to certify a noise file as trainable.
2. `configs/raw_source_mapping.yaml` — wide register → canonical mapping plus
   the calibration constants measured from the file.
3. `configs/system_parameters.yaml` — recalibrated from a 1.5 kW servo to the
   actual bench rig (safety-relevant; see SAFETY_AUDIT_LOG).
4. `preprocessing/synthesize_dataset.py` — generate 50 000 samples at 1 Hz with
   15 labelled fault episodes confined to the test split.
5. `configs/signal_registry.yaml` + `preprocessing/derive_signals.py` — 10 new
   computed signals; LSTM feature list 7 → 12.
6. Pipeline: ingest → derive → export CSV → windows → train → identify → evaluate.
7. `identification/identify_plant.py --data-csv` — fit the plant from the same
   series the LSTM trains on, excluding gaps and labelled anomalies.
8. `evaluation/evaluate_anomaly_detector.py` — score the exported ONNX against
   the labels.
9. `export/package_for_raspi.py` → verify → advisory smoke.

## Acceptance criteria

- [x] Raw file profiled; white-noise finding recorded and gated in code.
- [x] Every added signal is computed/inferred — no new sensor implied.
- [x] Anomalies confined to the test split (train/val stay nominal).
- [x] Plant identification passes all three R² gates.
- [x] LSTM anomaly model trained and exported to ONNX.
- [x] Detector scored against ground truth (not just training loss).
- [x] Artifact exported, checksums verified, advisory smoke passes.
- [x] `verify_no_plc_writes` → 0 violations.
- [x] Full test suite green.

## Files

**New**: `preprocessing/profile_raw_source.py`,
`preprocessing/synthesize_dataset.py`,
`evaluation/evaluate_anomaly_detector.py`,
`configs/raw_source_mapping.yaml`, `models/{cost_weights,constraints,
horizon_config,safety_envelope}.json`, `tests/test_raw_source_pipeline.py`

**Modified**: `configs/{system_parameters,signal_registry,dataset,
lstm_anomaly,project}.yaml`, `preprocessing/derive_signals.py`,
`db/create_historian.py`, `identification/identify_plant.py`,
`pipelines/run_pipeline.py`, `tests/test_lstm_training.py`, `.gitignore`

## Not done / deferred

- Real PLC data. Everything downstream is calibrated to the *ranges* of a file
  whose *dynamics* are invented. Re-run the whole chain on genuine logs before
  commissioning — the entry points take a `--data-csv` and need no code change.
- MPC QP unit scaling (OPEN_QUESTIONS #35) — a safety-tier change, out of scope.
- `max_safe_temp_c` is still unwired in `safety_envelope.py`
  (OPEN_QUESTIONS #31, unchanged from 2026-06-06).
