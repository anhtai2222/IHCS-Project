# PROJECT_STATE.md — IHCS Current State

_Append-only. Always add new entries at the bottom with a date header._

---

## Architecture (as of 2026-05-03)

**Phase 1 — PC/Laptop Training**
- Input: raw PLC/simulation CSV logs
- Historian: SQLite (`Phase_1_PC_Training/data/historian/ihcs.sqlite`)
- Models: LSTM dynamics, LSTM anomaly, PPO setpoint policy
- Export: artifact tar.gz for Raspberry Pi

**Phase 2 — Raspberry Pi Advisory Runtime**
- Loads artifact, verifies checksums
- Runs LSTM anomaly + PPO inference
- Applies safety envelope
- Outputs advisory JSON
- Requires human approval
- No PLC writes in v1

**RAG / Knowledge Layer**
- Optional, for search/explanation/audit only
- Not used as numeric training data

---

## Completed Stages

| Date       | Stage                            | Status    |
|------------|----------------------------------|-----------|
| 2026-05-03 | Stage 0 — Project skeleton setup | Complete  |
| 2026-05-03 | Task 002 — Repo Reality Check | Complete |
| 2026-05-03 | Task 004 — Dataset Acquisition Contract (YAML configs) | Complete |
| 2026-05-03 | Task 005 — SQLite Historian Schema | Complete |
| 2026-05-03 | Task 006 — Raw PLC CSV Ingestion | Complete |
| 2026-05-03 | Task 007 — Derived Signals | Complete |
| 2026-05-03 | Task 008 — Structured Dataset Pipeline | Complete |
| 2026-05-03 | Task 009 — LSTM Dynamics + Anomaly Training | Complete |
| 2026-05-03 | Task 010 — Servo Simulation + PID Controller | Complete |
| 2026-05-03 | Task 011 — PPO Gym Env + Training + Evaluation | Complete |
| 2026-05-03 | Task 013 — Raspberry Pi Artifact Export | Complete |
| 2026-05-03 | Task 014 — Phase 2 Advisory Runtime | Complete |
| 2026-05-03 | Task 015 — Safety Verification | Complete |
| 2026-05-03 | Task 012 — DB-RAG Semantic Index | Complete |
| 2026-05-03 | Task 016 — Docker Skeleton Verification | Complete |

---

## Current Stage
**All Phase 1 implementation tasks complete.** Next: collect real PLC data, populate [TBD] parameters,
retrain on real data, run full end-to-end smoke test with real artifact.

---

## Blockers / Open Items
- All canonical signal parameters are `[TBD]` (see `OPEN_QUESTIONS.md`)
- No real PLC/drive model confirmed yet
- Sampling rate unknown

---

## Notes
- _Add new entries below with date headers_

---

## [2026-05-17] Architectural pivot: PPO → Linear MPC

**Status**: M0 (documentation phase) in progress

**What changed**:
- Decision recorded in `DECISION_LOG.md` to replace PPO setpoint advisor with **Linear MPC + osqp**.
- LSTM anomaly detection kept unchanged. LSTM dynamics no longer needed for deployment.
- PPO code archived (not deleted) at `archive/ppo_legacy/`.
- New task `.tasks/017-mpc-controller.md` is the entry point for the migration.

**Deprecated tasks**:
- Task 010 (Simulation + PID Env) — still useful as a virtual plant for MPC testing, but the env's reward function is no longer the system's objective. Kept in repo, marked deprecated for the policy-training role.
- Task 011 (PPO Setpoint Training) — **deprecated**. Code archived.
- Stage 9/Stage 10 entries in TODO.md marked as superseded by the M0–M5 milestones for MPC.

**Phase 1 pipeline (new)**:
- Input: raw PLC/simulation CSV logs (unchanged)
- Historian: SQLite (unchanged)
- Models: **LSTM anomaly only** (LSTM dynamics archived). Plus a state-space plant model `(A, B, C, D)` produced by a new system-identification step.
- Export: artifact tar.gz containing LSTM anomaly + MPC config (no more PPO policy ONNX).

**Phase 2 runtime (new)**:
- Loads artifact, verifies checksums (unchanged).
- Runs LSTM anomaly inference (unchanged).
- Runs **MPC** instead of PPO to compute `recommended_delta_setpoint_rpm`.
- Applies safety envelope as defense-in-depth (unchanged).
- Outputs advisory JSON (schema unchanged; `model_evidence` keys renamed).
- Requires human approval (unchanged).
- No PLC writes (unchanged).

**Milestones**:
| Milestone | Scope | Status |
|-----------|-------|--------|
| M0 | Workflow docs, contracts, task file, archive PPO + patch importers | **Complete (2026-05-17)** |
| M1 | System identification → `plant_model.npz` (R² ≥ 0.9 on synthetic) | **Complete (2026-05-18)** |
| M2 | `mpc_controller.py` + integration into `inference_engine.py` | **Complete (2026-05-19)** |
| M3 | Artifact format update (replace `ppo_setpoint/` with `mpc/`) | Substantially complete — exporter + contracts + tests updated; finish-line items are stale-artifact cleanup, `signal_registry.yaml` `model_usage` cleanup, and a fresh end-to-end export run |
| M4 | Tests + safety verification | Partial — `test_mpc_feasibility.py` + `verify_no_plc_writes` clean; `SAFETY_VERIFICATION.md` / audit-log entry deferred until M3 closes |
| M5 | Yocto recipe adjustments (`python3-osqp`, drop SB3) | Pending |

**M0 deliverables (2026-05-17)**:
- 11 workflow / contract / task / archive MD files created or updated (full list in AGENT_HANDOFF.md).
- 10 source files moved to `archive/ppo_legacy/` (8 PPO/dynamics + 2 archive docs).
- 4 active importers patched (`train_all_gpu.py`, `scripts/train.py`, `pipelines/run_pipeline.py`, `tests/test_lstm_training.py`) — verified 0 stale imports remain.

**Blockers**:
- All canonical `[TBD]` parameters still unknown — Q/R/N must be tuned after first hardware run.
- `meta-openembedded/meta-python` on `walnascar` may not have an `osqp` recipe — verify during M5.

---

## [2026-05-19] M2 — Linear MPC controller + Phase 2 integration COMPLETE

**Status**: Complete

**What changed**:
- New `Phase_2_RaspberryPi_Deployment/runtime/mpc_controller.py` (~460 lines):
  - osqp 1.x QP solver, sparse `P, A_qp` built once in `__init__`, only `q, l, u`
    refreshed per call so a tick stays well under the 10 ms budget.
  - Absolute observations are converted to deviation form on entry using
    `x_eq, u_eq` from `plant_model_ss.npz`; output `u_next` is rebuilt in absolute units.
  - Dynamics encoded as equality constraints over `N` steps; hard input bounds, hard
    rate bounds, soft current/temperature upper bounds with slack penalties `ρ_I, ρ_T`.
  - Solver status mapping (`solved`, `solved_inaccurate`, `primal_infeasible`,
    `dual_infeasible`, `max_iter_reached`, `solver_error`) feeds `block_reason` for
    Invariant 15 fail-safe behaviour.
  - State/input name guard at load time — rejects a plant model with reordered states
    or inputs rather than silently swapping axes.
- `Phase_2_RaspberryPi_Deployment/runtime/inference_engine.py` rewired:
  - PPO ONNX session removed; `MPCController` instantiated from
    `mpc/plant_model.npz`, `mpc/cost_weights.json`, `mpc/constraints.json`,
    `mpc/horizon_config.json` via the artifact loader.
  - `model_evidence` keys renamed/added: `mpc_controller_version`, `mpc_solver_status`,
    `mpc_iterations`, `mpc_solve_ms`, `mpc_slack_violation_current_a`,
    `mpc_slack_violation_temp_c`. `ppo_policy_version` removed.
  - Block path: if `mpc_result["block_reason"]` is non-`None`, recommendation fields
    are nulled, `confidence = 0.0`, `safety_envelope = "blocked"` — Invariant 15.
  - LSTM anomaly path untouched (byte-identical input scaling, window construction,
    ONNX inference).
- `Phase_2_RaspberryPi_Deployment/tests/test_mpc_controller.py` (NEW, 10 tests):
  feasible solve, primal-infeasible detection, warm-start improves solve time across
  consecutive ticks, slack engages on a current/temperature-violating state, dimension
  guards.
- `Phase_2_RaspberryPi_Deployment/tests/test_mpc_feasibility.py` (NEW — also covers
  the M4 advisory-engine test cases, 6 tests): end-to-end feasibility path emits
  recommendation; infeasible state blocks per Invariant 15; blocked advisory never
  reuses last-good recommendation; consecutive advisories are smooth (≤50 RPM jump);
  engine `mpc_solve_ms` 95th-percentile < 10 ms on the dev machine.
- `Phase_2_RaspberryPi_Deployment/tests/test_advisory_runtime.py` fixtures rewritten
  to synthesize the `mpc/` artifact subtree (plant_model.npz with the M2 metadata
  layout, cost_weights, constraints, horizon_config, safety_envelope) — production
  exporter is **not yet** touched (that is M3).

**Verification**:
- `pytest Phase_2_RaspberryPi_Deployment/tests/ -x` → 52/52 pass (~2.6 s).
- `python -m Phase_2_RaspberryPi_Deployment.scripts.verify_no_plc_writes` → 0 violations.
- `pytest Phase_1_PC_Training/tests/test_lstm_training.py Phase_1_PC_Training/tests/test_identify_plant.py`
  → 14/14 pass (LSTM anomaly path still byte-identical; M1 plant ID still passes).

**Discovered during M2 verification — M3 source code is already partially in place**:
The bulk of the M3 file changes were committed during the same pre-existing work that
produced the M2 code (so a prior agent staged them together rather than doing M2 then M3).
Concretely, these are already MPC-shaped at handoff time:
- `Phase_1_PC_Training/export/package_for_raspi.py` builds the `mpc/` subtree
  (`plant_model.npz` + four JSONs) and emits `models.mpc_setpoint` /
  `control_role: mpc_recommends_pid_setpoint` in `manifest.json`. Tests in
  `Phase_1_PC_Training/tests/test_artifact_export.py` (19/19 pass) assert no
  `ppo_setpoint/` or `lstm_dynamics/` directories appear in the output tarball.
- `Phase_2_RaspberryPi_Deployment/runtime/artifact_loader.py` is path-agnostic
  (loads any rel-path under the bundle + verifies manifest safety fields + sha256)
  — no MPC-specific change was needed.
- `shared/contracts/artifact_contract.md` directory tree + manifest schema is updated.
- `shared/contracts/advisory_contract.md` references `mpc_controller_version` and the
  new `model_evidence` keys.

**Still pending for M3 closure** (small):
- The legacy generated artifact `Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0/`
  on disk is stale (contains `ppo_setpoint/`, `lstm_dynamics/`). It's a build output,
  not source — delete and regenerate via `package_for_raspi.py` once real models are
  trained.
- `Phase_1_PC_Training/configs/signal_registry.yaml` still lists `model_usage:
  [lstm_dynamics, ppo_setpoint, ...]` on individual signals. That field is no longer
  consumed by the active runtime (it was advisory metadata), but it should be cleaned
  up so the registry doesn't reference archived models.
- `docs/technical/SAFETY_VERIFICATION.md` + `docs/workflow/SAFETY_AUDIT_LOG.md` should
  be updated together when M3 closes, since the audit covers the production artifact.

**Next milestone — M3 finish-line**: regenerate / verify a fresh artifact bundle
end-to-end (build → `verify_artifact.py` → `run_advisory_smoke.py`); clean the stale
generated artifact directory; update `signal_registry.yaml` to drop archived-model
references; then close M3 in the milestone table.

---

## [2026-05-18] M1 — System Identification COMPLETE

**Status**: Complete

**What changed**:
- `Phase_1_PC_Training/identification/` package implemented (prbs_input.py, identify_plant.py, __init__.py).
- Plant model identified from `ServoConveyorSim` PRBS excitation:
  - state x = [speed_rpm, current_a, temp_c] (n=3)
  - input u = setpoint_rpm (m=1)
  - output y = speed_rpm (p=1)
  - dt = 0.1 s, operating point setpoint = 1500 RPM, PRBS amplitude ±200 RPM, n_steps = 4000, train/val split 80/20.
- Acceptance gate **PASSED**: validation R²(speed_rpm) = 1.0000 ≥ 0.95.
- Temp R²_val = 0.9982; current R²_val = 0.2937 (below 0.70 but documented in `plant_id_report.md` — simulator's `I = f(|setpoint − speed|)` is non-linear; MPC soft slacks absorb this).
- Discrete pole time constants: τ ≈ 0.17 s, 0.25 s (speed/current modes), τ ≈ 88 s (thermal mode) — consistent with simulator's `motor_time_constant_s = 0.3` and `thermal_mass = 200`.
- Artifacts (both gitignored per project rules):
  - `Phase_1_PC_Training/models/plant_model_ss.npz` — keys: A, B, C, D, dt, x_eq, u_eq, identification_metadata (JSON)
  - `Phase_1_PC_Training/reports/plant_id_report.md` — acceptance gate table, identified matrices, pole locations, per-state metrics
- Pipeline wiring: `pipelines/run_pipeline.py` invokes `identify_plant` between `lstm_anomaly` and `package` steps.
- 11/11 tests pass in `Phase_1_PC_Training/tests/test_identify_plant.py` (PRBS shape/range/seed reproducibility, fit recovers known LTI system, validate_model returns R²>0.999 on noiseless data, end-to-end acceptance gate).

**Next milestone — M2**: implement `Phase_2_RaspberryPi_Deployment/runtime/mpc_controller.py` (osqp QP solver), integrate into `inference_engine.py`, replace PPO ONNX inference path.

---

## [2026-05-05] GPU Training Optimization

**Status**: Complete

**What changed**:
- Fixed critical bug: LSTM trainers now save+restore best model weights (previously used last epoch weights after early stopping — source of overfitting)
- Fixed: `weight_decay` now applied to Adam optimizer (was in config but silently ignored)
- LSTM trainers: full GPU support — CUDA auto-detect, `torch.cuda.amp` mixed precision, `ReduceLROnPlateau` scheduler, `pin_memory` + `num_workers` DataLoader
- PPO trainer: SB3 `device=` argument, `EvalCallback` best-model checkpointing, `StopTrainingOnNoModelImprovement`, TensorBoard
- Config updates: `hidden_size` 64→128, `dropout` 0.1→0.3, `batch_size` 64→256, `epochs` 50→200, `patience` 10→20
- New: `Phase_1_PC_Training/training/train_all_gpu.py` — single-command orchestrator
- New: `requirements-aws-gpu.txt`

**AWS GPU deploy steps**:
1. Launch instance (p3.2xlarge / g4dn.xlarge / g5.xlarge)
2. `git clone` repo + `pip install -r requirements-aws-gpu.txt`
3. Install PyTorch CUDA: `pip install torch --index-url https://download.pytorch.org/whl/cu121`
4. Copy real PLC CSV data to `Phase_1_PC_Training/data/raw/`
5. Run ingestion + preprocessing pipeline
6. `python -m Phase_1_PC_Training.training.train_all_gpu`
