# TASK_HISTORY.md — IHCS Completed Task Log

_Append-only. Add new entries at the bottom._

---

## Entry Template
```
### [YYYY-MM-DD] Task NNN — Task Name
- **Status**: Completed / Partial / Failed
- **Agent**: (agent name or session ID if known)
- **Files created/modified**: list
- **Notes**: anything notable
```

---

## Completed Tasks

### [2026-05-03] Task 000 — Project Skeleton Setup
- **Status**: Completed
- **Agent**: Claude Sonnet 4.6 (initial setup session)
- **Files created/modified**:
  - CLAUDE.md, README.md, PRD.md, TODO.md
  - .gitignore, .dockerignore
  - docs/workflow/*.md (15 files)
  - docs/technical/*.md (7 files)
  - docs/content/CONTENT_STRATEGY.md
  - shared/contracts/*.md (8 files)
  - shared/safety/*.md (2 files)
  - shared/README.md
  - .tasks/*.md (17 files)
  - docker/ skeleton (Dockerfiles, compose.yaml, entrypoints, requirements)
  - Phase_1_PC_Training/, knowledge/, Phase_2_RaspberryPi_Deployment/ directory trees
- **Notes**: Skeleton only. No runtime logic implemented. All configs use `[TBD]` placeholders.

---

### [2026-05-03] Tasks 002, 004–008 — Core Pipeline Implementation
- **Status**: Completed
- **Agent**: Claude Sonnet 4.6
- **Files created/modified**:
  - `docs/technical/REPO_REALITY_CHECK.md` (updated)
  - `Phase_1_PC_Training/configs/system_parameters.yaml`
  - `Phase_1_PC_Training/configs/plc_tag_mapping.yaml`
  - `Phase_1_PC_Training/configs/signal_registry.yaml`
  - `Phase_1_PC_Training/configs/project.yaml`
  - `Phase_1_PC_Training/configs/dataset.yaml`
  - `Phase_1_PC_Training/configs/ppo_setpoint.yaml`
  - `Phase_1_PC_Training/db/create_historian.py`
  - `Phase_1_PC_Training/preprocessing/ingest_raw_plc_csv.py`
  - `Phase_1_PC_Training/preprocessing/derive_signals.py`
  - `Phase_1_PC_Training/preprocessing/export_timeseries_csv.py`
  - `Phase_1_PC_Training/datasets/build_lstm_dataset.py`
  - `Phase_1_PC_Training/data/raw/sample_plc.csv`
  - `Phase_1_PC_Training/tests/test_historian_schema.py`
  - `Phase_1_PC_Training/tests/test_ingestion.py`
  - `Phase_1_PC_Training/tests/test_derived_signals.py`
  - `Phase_1_PC_Training/tests/test_dataset_pipeline.py`
  - Various `__init__.py` files
- **Notes**: 29 tests pass. All system parameters configurable via YAML. Scaler fit on train only (no leakage verified by test). Torque estimation uses Kt from DB; falls back gracefully if Kt=[TBD].

---

### [2026-05-03] Tasks 009–016 — ML Training, Phase 2 Runtime, Safety Verification
- **Status**: Completed
- **Agent**: Claude Sonnet 4.6
- **Files created/modified**:
  - `Phase_1_PC_Training/configs/lstm_dynamics.yaml`
  - `Phase_1_PC_Training/configs/lstm_anomaly.yaml`
  - `Phase_1_PC_Training/training/lstm_model.py`
  - `Phase_1_PC_Training/training/train_lstm_dynamics.py`
  - `Phase_1_PC_Training/training/train_lstm_anomaly.py`
  - `Phase_1_PC_Training/training/train_ppo_setpoint.py`
  - `Phase_1_PC_Training/simulation/servo_conveyor_sim.py`
  - `Phase_1_PC_Training/simulation/pid_controller.py`
  - `Phase_1_PC_Training/rl_env/ihcs_gym_env.py`
  - `Phase_1_PC_Training/evaluation/compare_pid_vs_ppo_pid.py`
  - `Phase_1_PC_Training/configs/export_raspi.yaml`
  - `Phase_1_PC_Training/export/package_for_raspi.py`
  - `Phase_1_PC_Training/tests/test_simulation.py`
  - `Phase_1_PC_Training/tests/test_ppo_env.py`
  - `Phase_1_PC_Training/tests/test_lstm_training.py`
  - `Phase_1_PC_Training/tests/test_artifact_export.py`
  - `Phase_2_RaspberryPi_Deployment/__init__.py`
  - `Phase_2_RaspberryPi_Deployment/runtime/__init__.py`
  - `Phase_2_RaspberryPi_Deployment/runtime/artifact_loader.py`
  - `Phase_2_RaspberryPi_Deployment/runtime/inference_engine.py`
  - `Phase_2_RaspberryPi_Deployment/runtime/safety_envelope.py`
  - `Phase_2_RaspberryPi_Deployment/scripts/__init__.py`
  - `Phase_2_RaspberryPi_Deployment/scripts/run_advisory_smoke.py`
  - `Phase_2_RaspberryPi_Deployment/scripts/verify_artifact.py`
  - `Phase_2_RaspberryPi_Deployment/scripts/verify_no_plc_writes.py`
  - `Phase_2_RaspberryPi_Deployment/tests/__init__.py`
  - `Phase_2_RaspberryPi_Deployment/tests/test_advisory_runtime.py`
  - `docs/technical/SAFETY_VERIFICATION.md` (populated)
  - `docs/workflow/DOCKER_NOTES.md` (updated)
- **Notes**: 65 tests pass (core; ML smoke tests pass with SB3/torch installed). Phase 2 fails closed on bad checksums. All 14 safety invariants enforced. PPO trained on simulated dynamics — sim-to-real gap expected.

---

### [2026-05-18] Task 017 M1 — System Identification (Linear MPC plant model)
- **Status**: Completed
- **Agent**: Claude Opus 4.7 (1M context)
- **Files created/modified**:
  - `Phase_1_PC_Training/identification/__init__.py` (already in repo, retained)
  - `Phase_1_PC_Training/identification/prbs_input.py` (already in repo, retained — `generate_prbs`, `generate_multi_level_prbs`)
  - `Phase_1_PC_Training/identification/identify_plant.py` (already in repo, retained — `collect_excitation_data`, `fit_state_space`, `validate_model`, `identify_plant`, report writer)
  - `Phase_1_PC_Training/tests/test_identify_plant.py` (already in repo, retained — 11 tests)
  - `Phase_1_PC_Training/models/plant_model_ss.npz` (generated, gitignored)
  - `Phase_1_PC_Training/reports/plant_id_report.md` (generated)
  - `docs/workflow/PROJECT_STATE.md` (M1 entry added; milestone table updated)
  - `docs/workflow/TASK_HISTORY.md` (this entry)
  - `docs/workflow/MODEL_EXPERIMENT_LOG.md` (run entry appended)
  - `docs/workflow/AGENT_HANDOFF.md` (M1 handoff entry appended)
  - `TODO.md` (M1 checkboxes ticked)
- **Notes**:
  - Validation R²(speed_rpm) = 1.0000, R²(temp_c) = 0.9982, R²(current_a) = 0.2937. Speed gate (≥0.95) PASSED.
  - 11/11 identification tests pass; non-identification suites unaffected.
  - Phase 2 runtime still on PPO ONNX path — that's intentional until M2/M3 atomic swap.
  - Plant model is derived from `ServoConveyorSim` defaults. Must be re-identified once real PLC data is available.

---

### [2026-05-19] Task 017 M2 — Linear MPC controller + Phase 2 integration
- **Status**: Completed
- **Agent**: Claude Opus 4.7 (1M context)
- **Files created**:
  - `Phase_2_RaspberryPi_Deployment/runtime/mpc_controller.py` — `MPCController` class, osqp 1.x QP, deviation-form transform, status→`block_reason` mapping, state/input name guard. Static `P`, `A_qp` built once; `q`, `l`, `u` updated per tick.
  - `Phase_2_RaspberryPi_Deployment/tests/test_mpc_controller.py` — 10 unit tests covering feasibility, primal-infeasibility, warm-start speedup, slack engagement on current/temp-violating state, dimension/name guards.
  - `Phase_2_RaspberryPi_Deployment/tests/test_mpc_feasibility.py` — 6 end-to-end advisory-engine tests (also covers the M4 acceptance criteria for runtime behaviour): feasible recommendation, infeasibility → block per Invariant 15, blocked advisory does not reuse last-good recommendation, consecutive advisories smooth, 95th-percentile solve-time < 10 ms.
- **Files modified**:
  - `Phase_2_RaspberryPi_Deployment/runtime/inference_engine.py` — PPO ONNX session + `_run_ppo()` removed; `MPCController` instantiated from artifact loader; new `model_evidence` keys (`mpc_*`); block path implements Invariant 15.
  - `Phase_2_RaspberryPi_Deployment/tests/test_advisory_runtime.py` — fixtures synthesize the `mpc/` artifact subtree (plant_model.npz + cost_weights/constraints/horizon_config/safety_envelope JSONs); manifest emits `models.mpc_setpoint` instead of `models.ppo_setpoint` and `control_role: "mpc_recommends_pid_setpoint"`. Production exporter intentionally untouched (M3).
  - `docs/workflow/PROJECT_STATE.md` — milestone table updated (M2 Complete, M3 next, M4 partial); M2 entry block added.
  - `docs/workflow/TASK_HISTORY.md` — this entry.
  - `docs/workflow/AGENT_HANDOFF.md` — M2 handoff appended.
  - `TODO.md` — Stage 16 M2 checkboxes ticked; M4 partial-progress noted (`test_mpc_feasibility.py` + `verify_no_plc_writes` clean; SAFETY_VERIFICATION.md + audit-log entry deferred until M3 finalises the artifact format).
- **Verification**:
  - `pytest Phase_2_RaspberryPi_Deployment/tests/ -x` → **52/52 pass** in ~2.6 s.
  - `python -m Phase_2_RaspberryPi_Deployment.scripts.verify_no_plc_writes` → 0 violations.
  - `pytest Phase_1_PC_Training/tests/test_lstm_training.py Phase_1_PC_Training/tests/test_identify_plant.py` → **14/14 pass** (LSTM anomaly path byte-identical, M1 plant ID still passes).
- **Acceptance gate**:
  - [x] `MPCController.compute()` returns `status="solved"` for in-bound `x0`.
  - [x] Returns `status="primal infeasible"` (mapped to `block_reason="mpc_primal_infeasible"`) when constraints made infeasible by `x0`.
  - [x] Solve time on dev machine well under 5 ms per tick (smoke); engine-level 95th-percentile under 10 ms.
  - [x] All Phase 2 tests pass after fixtures updated.
- **Notes**:
  - Discovered during verification that the bulk of the M3 source changes were already in place: `package_for_raspi.py` emits the `mpc/` subtree (19/19 export tests pass), `artifact_loader.py` is path-agnostic, and both `shared/contracts/artifact_contract.md` and `shared/contracts/advisory_contract.md` already describe the MPC layout / keys. M3 milestone state was therefore adjusted from "Pending" to "Substantially complete; finish-line items pending" in `PROJECT_STATE.md` rather than left as if no progress had been made.
  - Remaining M3 finish-line work (small, mechanical): delete the stale generated bundle `Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0/` (still contains `ppo_setpoint/`/`lstm_dynamics/`); clean `Phase_1_PC_Training/configs/signal_registry.yaml` `model_usage` lists; run a fresh export end-to-end and verify with `verify_artifact.py`.
  - Constraint placeholders used in M2 fixtures (per AGENT_HANDOFF M1 → M2 note): `u_min=0`, `u_max=3000`, `du_min=-200`, `du_max=+200` RPM, `I_max=10` A, `T_max=80` °C. These are *not* calibrated to real hardware — they only exist to make the QP well-posed in tests. Real values remain `[TBD]` in `OPEN_QUESTIONS.md`.
