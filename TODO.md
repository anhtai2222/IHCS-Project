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

### M3 — Artifact format update (substantially complete; finish-line items pending)
- [x] Modify `Phase_1_PC_Training/export/package_for_raspi.py` — emits `mpc/` subtree, drops `lstm_dynamics/` and `ppo_setpoint/` (19/19 tests in `test_artifact_export.py` pass)
- [x] Modify `artifact_loader.py` — path-agnostic; verifies new `mpc/`-shaped layout via the runtime test suite (no code change required; the loader was already generic)
- [x] Update `shared/contracts/artifact_contract.md` — manifest schema + directory tree updated
- [x] Update `shared/contracts/advisory_contract.md` — `mpc_controller_version` + MPC `model_evidence` keys
- [ ] Delete the stale `Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0/` directory (legacy generated bundle with `ppo_setpoint/`/`lstm_dynamics/`)
- [ ] Clean `Phase_1_PC_Training/configs/signal_registry.yaml` `model_usage:` entries (still list archived `lstm_dynamics`/`ppo_setpoint`)
- [ ] Run `python -m Phase_1_PC_Training.export.package_for_raspi` end-to-end against a fresh build (real or smoke models) and verify with `verify_artifact.py`

### M4 — Tests + safety verification (partial — M3 must complete first)
- [x] Create `tests/test_mpc_feasibility.py` — feasible / infeasible / warm-start / smoothness / solve-time-budget (6 tests pass)
- [x] Re-run `verify_no_plc_writes.py` → 0 violations (against current Phase 2 runtime with MPC integrated)
- [ ] Update `docs/technical/SAFETY_VERIFICATION.md` — fold in MPC/Invariant 15 results (deferred until M3 artifact layout is finalised)
- [ ] Append `docs/workflow/SAFETY_AUDIT_LOG.md` entry (deferred until M3 finalised so the audit covers the production artifact format)

### M5 — Yocto recipe adjustments
- [ ] Modify `Phase_2_RaspberryPi_Deployment/yocto/meta-ihcs/recipes-ihcs/ihcs-runtime/ihcs-runtime_0.1.0.bb` — add `python3-osqp`, `python3-scipy`; remove SB3/gymnasium
- [ ] If `python3-osqp` recipe absent on walnascar → write recipe locally
- [ ] Verify `bitbake ihcs-image` succeeds
- [ ] Verify on booted Pi: `python3 -c "import osqp, scipy"` works

---

## Open Questions
See `docs/workflow/OPEN_QUESTIONS.md` for all `[TBD]` items.
