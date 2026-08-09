# TODO — IHCS Active Task List

_Updated by agents after each task. Append entries; do not delete completed items._

---

## Status Legend
- `[ ]` — pending
- `[x]` — completed
- `[~]` — in progress
- `[!]` — blocked / needs decision

---

## Stage 0 — Setup

- [x] Create directory skeleton
- [x] Create workflow memory files (`docs/workflow/`)
- [x] Create docs/contracts skeleton
- [x] Create task files (`.tasks/`)
- [x] Create Docker skeleton (`docker/`)
- [x] Create `.gitignore` and `.dockerignore`

---

## Stage 1 — Repo Reality Check

- [x] Run `002-repo-reality-check` — inspect repo, document mismatches in `REPO_REALITY_CHECK.md`

---

## Stage 2 — Docs and Contracts

- [x] Complete `003-docs-contracts-skeleton` — all contract files created

---

## Stage 3 — Dataset Acquisition Contract

- [x] Run `004-dataset-acquisition-contract` — YAML configs created (all hardware params still [TBD])

---

## Stage 4 — SQLite Historian Schema

- [x] Run `005-sqlite-historian-schema` — schema implemented + 7 tests pass

---

## Stage 5 — Raw PLC CSV Ingestion

- [x] Run `006-raw-plc-ingestion` — ingestor implemented + 8 tests pass

---

## Stage 6 — Derived Signals

- [x] Run `007-derived-signals` — derive_signals implemented + 6 tests pass

---

## Stage 7 — Structured Dataset Pipeline

- [x] Run `008-structured-dataset-pipeline` — export + windowing implemented + 8 tests pass

---

## Stage 8 — LSTM Training

- [x] Run `009-lstm-training` — LSTMModel, train_lstm_dynamics.py, train_lstm_anomaly.py, ONNX export, smoke tests

---

## Stage 9 — Simulation + PID Environment

- [x] Run `010-simulation-pid-env` — ServoConveyorSim (thermal + first-order dynamics), PIDController, 10 tests

---

## Stage 10 — PPO Setpoint Training (DEPRECATED 2026-05-17)

- [x] Run `011-ppo-setpoint-training` — IHCSEnv (gymnasium), train_ppo_setpoint.py (SB3 + stub fallback), compare_pid_vs_ppo_pid.py
- **NOTE**: Replaced by Linear MPC. See `.tasks/017-mpc-controller.md` and DECISION_LOG [2026-05-17]. Code archived to `archive/ppo_legacy/`.

---

## Stage 11 — Raspberry Pi Artifact Export

- [x] Run `013-raspi-artifact-export` — package_for_raspi.py, versioned artifact bundle, checksums.sha256, manifest.json, tar.gz, 16 tests

---

## Stage 12 — Phase 2 Advisory Runtime

- [x] Run `014-phase2-advisory-runtime` — ArtifactLoader (fails closed), InferenceEngine, SafetyEnvelope, advisory JSON conforming to advisory_contract.md, 20 tests

---

## Stage 13 — Safety Verification

- [x] Run `015-safety-verification` — 0 PLC write violations, all invariants tested, SAFETY_VERIFICATION.md populated

---

## Stage 14 — Optional DB-RAG Index

- [x] Run `012-db-rag-index` — `generate_chunks.py`, `build_index.py`, `retrieval.py` implemented; FAISS/sentence-transformers optional; 12 tests pass

---

## Stage 15 — Docker Dev Environment

- [x] Run `016-docker-dev-environment` — Docker skeleton verified, DOCKER_NOTES.md updated

---

## Next Steps (real hardware)

- [ ] Obtain PLC model + register map → populate `[TBD]` tags in `plc_tag_mapping.yaml`
- [ ] Obtain motor specs → populate `[TBD]` values in `system_parameters.yaml`
- [ ] Collect real PLC CSV data → run ingestion pipeline
- [ ] Re-derive signals with real Kt
- [ ] Re-train LSTM anomaly + re-identify plant model on real data (PPO step REMOVED)
- [ ] Run `package_for_raspi.py` → deploy artifact to Raspberry Pi
- [ ] Run `run_advisory_smoke.py <artifact_dir>` on Pi to validate end-to-end

---

## Stage 16 — PPO → Linear MPC migration (2026-05-17, active)

See `.tasks/017-mpc-controller.md` for full milestone breakdown.

### M0 — Workflow docs + archive PPO (no Python code) — COMPLETE 2026-05-17
- [x] DECISION_LOG.md entry [2026-05-17]
- [x] PROJECT_STATE.md milestone table
- [x] safety_invariants.md — Invariant 5 reframed, Invariant 15 added
- [x] shared/contracts/mpc_contract.md created
- [x] .tasks/017-mpc-controller.md created
- [x] OPEN_QUESTIONS.md — items 21–30
- [x] RISK_REGISTER.md — 4 new MPC risks
- [x] AGENT_HANDOFF.md — handoff entry [2026-05-17]
- [x] Archive PPO code → `archive/ppo_legacy/` (10 files: 8 source + README + rationale)
- [x] Patch active importers: `train_all_gpu.py`, `scripts/train.py`, `pipelines/run_pipeline.py`, `tests/test_lstm_training.py`
- [x] Verify 0 stale imports of archived modules

### M1 — System identification — COMPLETE 2026-05-18
- [x] Create `Phase_1_PC_Training/identification/prbs_input.py`
- [x] Create `Phase_1_PC_Training/identification/identify_plant.py`
- [x] Run identification on `ServoConveyorSim` excitation data
- [x] Produce `Phase_1_PC_Training/models/plant_model_ss.npz` (gitignored)
- [x] Produce `Phase_1_PC_Training/reports/plant_id_report.md` (R², RMSE)
- [x] Test: shapes correct (A=(3,3), B=(3,1), C=(1,3), D=(1,1)), speed R²_val = 1.0000 ≥ 0.95
- [x] Wire `identify_plant` step into `pipelines/run_pipeline.py`
- [x] 11/11 tests pass (`Phase_1_PC_Training/tests/test_identify_plant.py`)

### M2 — MPC controller code — COMPLETE 2026-05-19
- [x] Create `Phase_2_RaspberryPi_Deployment/runtime/mpc_controller.py` (osqp 1.x, deviation-form, warm-start)
- [x] Modify `inference_engine.py` — PPO ONNX path removed; MPC drives recommendation; new `model_evidence` keys; Invariant 15 enforced
- [x] Create `Phase_2_RaspberryPi_Deployment/tests/test_mpc_controller.py` (10 tests pass)
- [x] Update `test_advisory_runtime.py` fixtures to use `mpc/` artifact layout (21 tests pass)

### M3 — Artifact format update — COMPLETE 2026-05-19
- [x] Modify `Phase_1_PC_Training/export/package_for_raspi.py` — emits `mpc/` subtree, drops `lstm_dynamics/` and `ppo_setpoint/` (19/19 tests pass)
- [x] Modify `artifact_loader.py` — path-agnostic; verifies new `mpc/`-shaped layout (no code change required; loader was already generic)
- [x] Update `shared/contracts/artifact_contract.md` — manifest schema + directory tree updated
- [x] Update `shared/contracts/advisory_contract.md` — `mpc_controller_version` + MPC `model_evidence` keys
- [x] Delete the stale `Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0/` directory (and `releases/*.tar.gz`); `.gitkeep` restored
- [x] Clean `Phase_1_PC_Training/configs/signal_registry.yaml` `model_usage:` entries (only `lstm_anomaly`/`mpc_setpoint` remain)
- [x] Run `python -m Phase_1_PC_Training.export.package_for_raspi` end-to-end; `verify_artifact.py` → 0; `run_advisory_smoke.py` → `[OK] All safety invariants satisfied`

### M4 — Tests + safety verification — COMPLETE software-side 2026-05-19
- [x] Create `tests/test_mpc_feasibility.py` — feasible / infeasible / warm-start / smoothness / solve-time-budget (6 tests pass)
- [x] Re-run `verify_no_plc_writes.py` → 0 violations
- [x] Update `docs/technical/SAFETY_VERIFICATION.md` — Run 2026-05-19 section with fresh-export evidence, all five invariants re-verified, static greps, and a 9-row deferred-to-commissioning table
- [x] Append `docs/workflow/SAFETY_AUDIT_LOG.md` entry [2026-05-19] covering M3 closure + M4 final verification

### M5 — Yocto recipe adjustments — COMPLETE software-side 2026-05-19
- [x] `ihcs-runtime_0.1.0.bb` RDEPENDS includes `python3-osqp`, `python3-scipy`; no `python3-stable-baselines3`/`python3-gymnasium` references anywhere in layer (grep clean)
- [x] Local fallback recipe `python3-osqp_1.1.1.bb` written; sha256 pinned to upstream PyPI sdist (`1719e6a8...d7acf4`, verified against `pypi.org/pypi/osqp/1.1.1/json`); comment documents the "upstream → local → source" build-time preference order
- [x] `ihcs-image.bb` installs `python3-osqp` and `python3-scipy` alongside numpy / pyyaml / onnxruntime
- [x] Zero `[TBD]` markers remain in `Phase_2_RaspberryPi_Deployment/yocto/` (grep clean)
- [ ] **Commissioning-only**: verify `bitbake ihcs-image` succeeds on `walnascar` (requires Yocto build environment)
- [ ] **Commissioning-only**: on booted Pi 4 confirm `python3 -c "import osqp, scipy"` exits 0
- [ ] **Commissioning-only**: replace `ihcs-advisory.service` `ExecStart` smoke placeholder with the production polling loop once PLC interface is implemented (see `SAFETY_VERIFICATION.md` Run 2026-05-19 deferred table row #7)

---

## [2026-06-06] Data input review — `temp_c` reclassified

- [x] Confirm the real measured inputs from the system DB are exactly 4:
      `setpoint_rpm`, `speed_rpm`, `current_a`, `voltage_v`
- [x] Reclassify `temp_c` in `signal_registry.yaml` as derived/estimated (no
      sensor; I²R estimate), quality flag 2 — code behaviour unchanged
- [x] Record decision (DECISION_LOG), data issue (DATASET_ISSUES), resolve
      OPEN_QUESTIONS #5
- [ ] **Deferred (safety)**: decide whether `safety_envelope.py` should enforce a
      hard `max_safe_temp_c` block — currently temp is only a soft MPC slack
      (OPEN_QUESTIONS #31)
- [ ] **Commissioning**: calibrate the I²R temperature estimator against real
      motor thermals (OPEN_QUESTIONS #32)

---

## Open Questions
See `docs/workflow/OPEN_QUESTIONS.md` for all `[TBD]` items.

---

## Stage 17 — Bench-rig dataset build + model training (`.tasks/018-bench-rig-dataset.md`)

_Added 2026-07-28. Turns the supplied raw acquisition file into trained,
exported, verified model artifacts._

### Raw-source handling
- [x] Profile `synthetic_ai_data.csv` — `preprocessing/profile_raw_source.py`
- [x] Record the white-noise finding (DATASET_ISSUES [2026-07-28]) and gate it in code
- [x] Map wide registers → canonical signals — `configs/raw_source_mapping.yaml`
- [x] Identify dead channels (`D4`/`D5`/`D6`) and the redundant `INA_mW = INA_V*INA_mA`

### Calibration
- [x] Recalibrate `system_parameters.yaml` from 1.5 kW servo → bench rig
- [x] File the safety-limit change in `SAFETY_AUDIT_LOG.md`
- [x] Add a `simulation:` block so generation and identification share constants
- [x] Author bench-scale MPC configs (`models/*.json`) replacing the exporter's defaults
- [x] Keep those four JSONs out of the models/ gitignore (they are source, not build output)

### Dataset
- [x] `preprocessing/synthesize_dataset.py` — 50 000 samples @ 1 Hz
- [x] Setpoints drawn from the observed discrete command alphabet
- [x] 15 labelled fault episodes confined to the test split
- [x] Emit per-sample ground-truth labels

### Features
- [x] 10 computed signals added to the registry + `derive_signals.py`
- [x] LSTM feature list 7 → 12
- [x] Audit every feature for degeneracy (found + fixed the saturating error integral)
- [x] Document the exact `load_torque_est_nm` ~ `current_a` collinearity

### Models
- [x] Plant identified from the dataset (`--data-csv`), anomalies excluded
- [x] All three R² gates pass (speed 0.9986 / current 0.9584 / temp 0.9988)
- [x] Add the conditioning caveat to `plant_id_report.md`
- [x] Train the LSTM anomaly model → `model.onnx`
- [x] Score the exported ONNX against ground truth (`evaluation/evaluate_anomaly_detector.py`)

### Export + verification
- [x] `package_for_raspi.py` → bundle + tar.gz
- [x] `verify_artifact.py` → checksums + safety fields
- [x] `run_advisory_smoke.py` → all safety invariants
- [x] `verify_no_plc_writes` → 0 violations
- [x] Full test suite green

### Deferred (needs hardware)
- [ ] Re-run the whole chain on genuine logged PLC data — everything downstream is
      calibrated to the *ranges* of a file whose *dynamics* are generated
- [ ] Confirm `D8116` full-scale calibration against the drive (OPEN_QUESTIONS #33)
- [ ] Measure the real mechanical time constant (OPEN_QUESTIONS #34)
- [ ] MPC QP per-state unit scaling (OPEN_QUESTIONS #35) — safety-tier change
- [ ] Confirm whether `D4`/`D5`/`D6` are truly unused (OPEN_QUESTIONS #36)
- [ ] Establish whether the INA219 ranges are clipping limits (OPEN_QUESTIONS #37)
- [ ] `max_safe_temp_c` still unwired in `safety_envelope.py` (OPEN_QUESTIONS #31, unchanged)

---

## [2026-08-04] After the real-data feature rebuild (Task 019)

Task 019 is complete on the software side. What remains:

### Immediate — required before any artifact ships
- [ ] **Retrain the LSTM anomaly model** on the new 10-feature dataset
      (`train_windows.npz` is 19 350 × 50 × 10). Any existing model/ONNX is
      12-wide and must not be shipped.
- [ ] **Re-export the Raspberry Pi artifact** (`package_for_raspi.py`), then
      `verify_artifact.py` and `run_advisory_smoke.py`. The bundled
      `preprocessing/feature_list.json` is what Phase 2 reads — it must be the
      new 10-feature list.
- [ ] **Score the detector**: `inject_eval_faults.py` already produces 15
      labelled episodes on the real test split; P/R/F1 needs the exported ONNX.
      Report every number with the `synthetic_overlay_on_real_baseline` caveat.

### Next acquisition — what to ask the rig for
- [ ] **Deliberate excitation** (OPEN_QUESTIONS #37). The present file gives
      ~10 genuine operating-point steps, most in one 7-minute burst. Ask for a
      multi-level staircase or PRBS spread across the whole run.
- [ ] **Record at least one real fault** if it can be done safely. Every
      detection metric is synthetic-overlay until then.
- [ ] Log an **absolute timestamp** (date + hour). The present `MM:SS.f` clock
      wraps hourly and has to be unwrapped heuristically.

### Decisions still open
- [ ] #33 — confirm the command-register calibration against the drive parameter.
- [ ] #36 — decide whether to rename the advisory wire fields away from
      "setpoint" before first deployment.
- [ ] #38 — confirm whether the final system will have a real speed loop. The
      architecture text still assumes a PID that does not exist in the data.

---

## Stage 19 — Retrain on `ai_training_data6/7.csv` (2026-08-08)

Feature set unchanged (10). Dataset swap + the reader/calibration/split changes
it forced. Full audit in TASK_HISTORY [2026-08-08].

- [x] Profile both files — `temporally_structured: true` on both
- [x] Re-measure `command_calibration` (43 anchors, 12 641 settled samples)
- [x] Rewrite `raw_source_mapping.yaml` for the 6-column headered format
- [x] `ingest_bench_csv.py` — headered reader, absolute clock, N files → N runs
- [x] NEW `datasets/splitting.py` — segments, blocked split, purge, windowing
- [x] `build_lstm_dataset.py` gap-aware; writes `split_index.npz` + `dataset_frame.csv`
- [x] Both evaluators read the split assignment; fault budget scaled to the split
- [x] `run_pipeline.py` — N-file ingest, and abort downstream when export fails
- [x] Retrain LSTM (val MSE 0.34071, epoch 76/200)
- [x] Re-identify plant (val R² speed 0.9999 / current 0.9806 — both pass)
- [x] Evaluate (13/14 episodes, F1 0.704 at a 17.6% base rate, 61.7x ratio)
- [x] Re-export + verify + advisory smoke
- [x] Redeploy + smoke-test the Yocto `plc-app` model set
- [x] Update tests (116/116 Phase 1, 52/52 Phase 2)
- [x] Fix ERROR_LOG E11 (gap unit bug), E12 (split/frame misalignment), E13 (report label)

### Now the top of the backlog
- [ ] **#40 — bidirectional excitation.** Both sweeps are monotonic UP; zero
      down-steps in 832 transitions. Nothing has observed deceleration. This
      supersedes #37, which the sweep coverage resolved.
- [ ] **#39 — explain the register scaling change** between data4 and data6/7
      (~3200 → 20.63 V then, 23.94 V now). Until then no calibration may be
      carried between acquisitions.
- [ ] **#41 — agree a base rate** for reported detection metrics.
- [ ] Record at least one **real fault**; every metric is synthetic-overlay.
- [ ] `settings.json: ai.command_register` is still `null` (costs ~0.18 recall).

---

## Stage — Documentation (2026-08-09)

- [x] `docs/technical/MODULE_REFERENCE.md` — whole-system, module-by-module reference
- [ ] **Resolve the PID/servo contract mismatch** (owner decision required):
      `safety_invariants.md` Invariant 6, `shared/contracts/mpc_contract.md`,
      `manifest.json: control_role`, and `docs/technical/ARCHITECTURE.md` all still
      describe a PID low-level controller; ARCHITECTURE.md also still describes PPO.
      The rig is open loop and the MPC advises a voltage/duty command.
      See `REAL_DATASET_FEATURE_SPEC.md §Q2` and `MODULE_REFERENCE.md` §2 / §12.6.
- [ ] Rewrite `docs/technical/ARCHITECTURE.md` for the MPC architecture (PPO removed
      2026-05-17; the file has not been updated since).
