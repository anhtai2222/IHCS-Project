# Task 019 — Real-data feature rebuild

**Status**: Complete (software) — 2026-08-04
**Supersedes**: `.tasks/018-bench-rig-dataset.md`
**Authority**: `docs/technical/REAL_DATASET_FEATURE_SPEC.md` (approved 2026-08-04)

## Request

Remove the synthetic data-generation step. Rebase the model inputs on the real
acquisition file (`ai_training_data4.csv`) using its actual channels. Determine
the input feature set **before** changing any source code.

## Why task 018 is superseded

Task 018 generated the training trajectories because the acquisition file
available then had no temporal structure (|autocorr| ≤ 0.0176 at every lag on
every channel). `ai_training_data4.csv` does have structure — `speed_rpm`
acf(1) = 0.9986 — so the precondition for generation is gone.

## Channel map (from the operator's legend; the file has no header)

| Col | Legend (VN) | Canonical | Unit |
|---|---|---|---|
| 0 | phút, giây, ms | elapsed time, wraps hourly | s |
| 1 | Tốc độ thực tế | `speed_rpm` | rpm |
| 2 | Điện áp | `voltage_v` | V |
| 3 | Cường độ dòng điện | `current_a` | A |
| 4 | Giá trị thanh ghi gửi về PLC | `cmd_register` | count |

## Deliverables

- [x] Specification approved before implementation — `REAL_DATASET_FEATURE_SPEC.md`
- [x] `preprocessing/ingest_bench_csv.py` (clock unwrap, 1 Hz resample, despike)
- [x] `synthesize_dataset.py` archived to `archive/synthesis_legacy/`
- [x] `raw_source_mapping.yaml` rewritten; `synthesis:` deleted
- [x] `system_parameters.yaml` recalibrated; `simulation:` deleted
- [x] Feature set 12 → 10, registry + historian definitions updated
- [x] `derive_signals.py` reworked, trailing (causal) rolling windows
- [x] Plant identification → 2-state, blocked train/val split
- [x] `mpc_controller.py` name-resolved indices, optional thermal constraint,
      output clamped to declared bounds
- [x] `evaluation/inject_eval_faults.py` — synthetic faults at scoring time only
- [x] Contracts updated (`mpc`, `advisory`, `artifact`)
- [x] Tests updated and green — Phase 1 112, Phase 2 52

## Acceptance evidence

| Gate | Result |
|---|---|
| Source file certified trainable | `temporally_structured: true` |
| Ingestion | 27 688 rows @ 1 Hz from 42 815 raw; 9 glitch samples repaired; 4 real stops preserved |
| Dataset | 19 350 / 4 107 / 4 109 windows, 10 features |
| Plant ID | val R² speed 0.9665 (≥ 0.95), current 0.9815 (≥ 0.70) |
| Tests | 164/164 |
| Safety | `verify_no_plc_writes` → 0 violations |

## Follow-ups (not in scope here)

1. Retrain the LSTM anomaly model on the 10-feature dataset; re-export and
   verify the Raspberry Pi artifact. Any existing bundle is 12-wide and stale.
2. OPEN_QUESTIONS #36 — advisory wire-field names still say "setpoint".
3. OPEN_QUESTIONS #37 — the next acquisition needs deliberate excitation.
4. OPEN_QUESTIONS #38 — confirm whether the final system will have a real speed
   loop; the architecture text still assumes one.
