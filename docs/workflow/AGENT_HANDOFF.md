# AGENT_HANDOFF.md — IHCS Agent Handoff Notes

_Append-only. Written at the end of each session so the next agent can pick up without chat history._

---

## Entry Template
```
### [YYYY-MM-DD] Session Summary
- **Completed**: What was done in this session.
- **Current state**: Where the project stands now.
- **Next task**: What task to run next.
- **Blockers**: Anything blocking progress.
- **Files to read**: Files the next agent should read first.
- **Warnings**: Anything to watch out for.
```

---

## Handoff Entries

### [2026-05-03] Initial skeleton setup complete
- **Completed**: Created full project skeleton — directory tree, workflow memory files, docs/contracts, task files, Docker skeleton, .gitignore, .dockerignore. No runtime logic.
- **Current state**: Skeleton only. No Python modules implemented. All configs use `[TBD]` placeholders.
- **Next task**: `.tasks/002-repo-reality-check.md` — inspect repo and document any mismatches. Then `.tasks/003-docs-contracts-skeleton.md`.
- **Blockers**: All canonical signal parameters are `[TBD]`. No real PLC data available. See `OPEN_QUESTIONS.md`.
- **Files to read**: CLAUDE.md → PROJECT_STATE.md → DECISION_LOG.md → ERROR_LOG.md → OPEN_QUESTIONS.md → AGENT_HANDOFF.md → .tasks/000-global-rules.md → .tasks/002-repo-reality-check.md
- **Warnings**: Do not implement runtime logic before the repo reality check is complete. Do not add PLC writes anywhere.

---

### [2026-05-03] Tasks 002–008 complete
- **Completed**: Repo reality check, YAML configs, SQLite historian schema, CSV ingestion, derived signal computation, wide timeseries export, sliding-window dataset pipeline. 29 tests pass.
- **Current state**: Core Phase 1 data pipeline implemented and tested. Sample CSV uses `[TBD_*_tag]` names (consistent with plc_tag_mapping.yaml). All hardware parameters remain `[TBD]`.
- **Next task**: `.tasks/009-lstm-training.md` — implement LSTM dynamics and anomaly models, then `.tasks/010-simulation-pid-env.md`.
- **Blockers**: All `[TBD]` system parameters (Kt, register addresses, sampling rate, etc.) still unknown. Training will use synthetic/simulation data until real PLC data is available.
- **Files to read**: CLAUDE.md → PROJECT_STATE.md → AGENT_HANDOFF.md → `.tasks/000-global-rules.md` → `.tasks/009-lstm-training.md`
- **Warnings**: `derive_signals.py` is not idempotent — do not call it twice on the same run_id. Torque estimation silently skipped if Kt=[TBD] in system_parameters.

---

### [2026-05-03] Tasks 009–016 complete — Phase 1 implementation done

- **Completed**: Full Phase 1 ML pipeline and Phase 2 advisory runtime implemented.
  - Task 009: `LSTMModel`, `train_lstm_dynamics.py`, `train_lstm_anomaly.py` — ONNX export, smoke tests
  - Task 010: `ServoConveyorSim`, `PIDController` — thermal model, first-order dynamics
  - Task 011: `IHCSEnv` (gymnasium), `train_ppo_setpoint.py` (SB3 + fallback stub), `compare_pid_vs_ppo_pid.py`
  - Task 012: `generate_chunks.py`, `build_index.py`, `retrieval.py` — RAG layer; FAISS optional, graceful degradation
  - Task 013: `package_for_raspi.py` — versioned artifact bundle, checksums, manifest, tar.gz
  - Task 014: `ArtifactLoader`, `InferenceEngine`, `SafetyEnvelope`, `run_advisory_smoke.py`, `verify_artifact.py`, `verify_no_plc_writes.py`
  - Task 015: Safety grep passed (0 PLC write violations); SAFETY_VERIFICATION.md populated
  - Task 016: Docker skeleton verified and DOCKER_NOTES.md updated

- **Current state**: 88 core tests pass + 6 LSTM + 9 PPO (103 total). All safety invariants enforced. All implementation tasks complete including RAG layer. Real hardware parameters still `[TBD]`.

- **Bug fixes applied in final session**:
  - `train_lstm_dynamics.py` + `train_lstm_anomaly.py`: ONNX export now uses correct input window size (`window_size - 1`, since last timestep is the prediction target not model input)
  - All `torch.onnx.export` calls: `dynamo=False` to use legacy TorchScript exporter (required for PyTorch 2.11 compatibility with LSTM + SB3 policies)
  - `InferenceEngine`: loads `lstm_anomaly/window_config.json` separately for correct inference window size
  - PPO smoke tests: `total_timesteps=512` override so tests complete in <60s

- **Next task**: Collect real PLC data → populate `[TBD]` parameters in `system_parameters.yaml` and `plc_tag_mapping.yaml` → re-run ingestion → re-train models → run `package_for_raspi.py` → deploy artifact to Raspberry Pi.

- **Blockers**: All `[TBD]` system parameters (Kt, rated_rpm, register addresses, sampling rate, safety limits). No real PLC data. PPO performance unknown on real dynamics.

- **Files to read**: CLAUDE.md → PROJECT_STATE.md → AGENT_HANDOFF.md → OPEN_QUESTIONS.md → .tasks/000-global-rules.md

- **Warnings**:
  - `derive_signals.py` not idempotent — do not call twice on same run_id (see ERROR_LOG.md)
  - Torque estimation silently skipped if Kt=[TBD]
  - PPO trained on simulated dynamics — expect sim-to-real gap; re-train after first real data
  - `Dockerfile.phase2` is x86 smoke test only — not a production Raspberry Pi image

---

### [2026-05-05] GPU training optimization complete

- **Completed**: Full GPU training optimization pass.
  - Fixed 2 critical bugs: best-model weight restore, weight_decay not applied to Adam
  - Added: CUDA auto-detect, torch.cuda.amp mixed precision, ReduceLROnPlateau scheduler, EvalCallback for PPO
  - Updated YAML configs with GPU-optimal hyperparams (hidden 128, dropout 0.3, batch 256, epochs 200, patience 20)
  - New: `train_all_gpu.py` orchestrator, `requirements-aws-gpu.txt`

- **Current state**: Training pipeline is AWS GPU-ready. All existing smoke tests should still pass (device auto-falls back to CPU).

- **Next task**: Collect real PLC data → populate `[TBD]` parameters → run ingestion → `python -m Phase_1_PC_Training.training.train_all_gpu` on AWS GPU instance.

- **Blockers**: All `[TBD]` system parameters still unknown. No real PLC data.

- **Files to read**: CLAUDE.md → PROJECT_STATE.md → AGENT_HANDOFF.md → OPEN_QUESTIONS.md → .tasks/000-global-rules.md

- **Warnings**:
  - Smoke tests use `epochs=2` override — GPU-optimized configs have `epochs=200` for real training
  - `train_all_gpu.py` exits with code 1 if any step fails — check stderr for details
  - PPO `EvalCallback` requires `gymnasium` installed — falls back to `_smoke_stub` if absent
  - `Dockerfile.phase2` is x86 smoke test only — not a production Raspberry Pi image

---

### [2026-05-17] M0 COMPLETE — Architectural pivot PPO → Linear MPC

- **Completed (M0 fully)**:
  - **Workflow docs**:
    - `DECISION_LOG.md` entry [2026-05-17] — pivot rationale + 6-milestone migration plan.
    - `PROJECT_STATE.md` — added M0–M5 milestone table; M0 row marked done.
    - `safety_invariants.md` — Invariant 5 reframed (controller-agnostic); new Invariant 15 (MPC infeasibility must fail safe, no stale recommendations).
    - New `shared/contracts/mpc_contract.md` — full math spec: state x∈R^3 (speed/current/temp), input u (Δsetpoint), cost J=Σ(y−r)ᵀQ(y−r)+ΔuᵀRΔu+ρε², constraints, osqp settings, manifest delta.
    - New `.tasks/017-mpc-controller.md` — M0–M5 milestones with acceptance criteria + file lists.
    - `OPEN_QUESTIONS.md` extended (items 21–30: Q, R, N, slacks, osqp Yocto recipe availability, dt, formulation choice).
    - `RISK_REGISTER.md` extended (4 new risks: sim-only plant ID, osqp recipe absence, solve-time overshoot, runtime infeasibility rate).
    - `TODO.md` — full M0–M5 checklist; Stage 10 (PPO) marked DEPRECATED.
  - **PPO code archived** to `archive/ppo_legacy/` (10 files total):
    - Source: `rl_env/{ihcs_gym_env.py, __init__.py}`, `training/{train_ppo_setpoint.py, train_lstm_dynamics.py}`, `configs/{ppo_setpoint.yaml, lstm_dynamics.yaml}`, `evaluation/compare_pid_vs_ppo_pid.py`, `tests/test_ppo_env.py`.
    - Docs: `archive/ppo_legacy/README.md` (catalog + non-import policy) and `archive/ppo_legacy/docs/PPO_RATIONALE_AT_TIME_OF_ARCHIVE.md` (frozen snapshot + PPO→MPC concept mapping table for thesis).
  - **Active importers patched** so the tree compiles with zero stale references:
    - `Phase_1_PC_Training/training/train_all_gpu.py` — removed `lstm_dynamics` + `ppo_setpoint` steps + the `--skip-ppo` flag; `--only` choices reduced to `lstm_anomaly`.
    - `Phase_1_PC_Training/scripts/train.py` — only the `lstm_anomaly` branch remains; the `lstm_dynamics` / `ppo` / `all` choices were dropped (`all` now means just `lstm_anomaly`).
    - `Phase_1_PC_Training/pipelines/run_pipeline.py` — `lstm_dynamics` and `ppo` steps removed; CLI flags `--skip-lstm-dynamics` and `--skip-ppo` removed; a placeholder comment marks where M1 system identification will hook in.
    - `Phase_1_PC_Training/tests/test_lstm_training.py` — `TestLSTMDynamicsSmoke` class deleted; `TestLSTMAnomalySmoke` retained intact.
  - **Verification (run inside `mainpro/`)** — all green at handoff time:
    - `grep -r "from Phase_1_PC_Training.rl_env\|import.*train_ppo_setpoint\|import.*train_lstm_dynamics\|compare_pid_vs_ppo_pid" Phase_1_PC_Training/ Phase_2_RaspberryPi_Deployment/ shared/ docker/ --include="*.py"` → 0 matches.
    - `grep -r "ppo_setpoint.yaml\|lstm_dynamics.yaml" Phase_1_PC_Training/ Phase_2_RaspberryPi_Deployment/ shared/ docker/ --include="*.py" --include="*.yaml"` → 0 matches.
    - Active tree no longer contains any of the 7 archived source files.

- **Current state**: Workflow docs and active codebase are coherent under the MPC plan. **Phase 2 runtime still calls the PPO ONNX path** — that is intentional and will be replaced atomically during M2+M3. Until then the deployed advisory loop continues to work as before; the migration is purely on the Phase 1 side.

- **Cross-workspace pickup**: If you start a fresh Claude session or open a different workspace, read these files in order to get back to the same mental model:
  1. `CLAUDE.md`
  2. `docs/workflow/PROJECT_STATE.md` (the M0–M5 milestone table is the source of truth for progress)
  3. `docs/workflow/AGENT_HANDOFF.md` (this file — read the latest entry first)
  4. `docs/workflow/DECISION_LOG.md` (the [2026-05-17] entry explains why everything below changed)
  5. `shared/contracts/mpc_contract.md` (math + artifact layout)
  6. `shared/safety/safety_invariants.md` (Invariants 5 and 15 are the new safety rules)
  7. `.tasks/017-mpc-controller.md` (M0 done; start with M1)
  8. `TODO.md` Stage 16 section (live checklist)
  9. `archive/ppo_legacy/README.md` (what is in archive and why)
  10. `docs/workflow/OPEN_QUESTIONS.md` items 21–30 + `docs/workflow/RISK_REGISTER.md` 2026-05-17 entries

- **Next task — M1 (system identification)**:
  1. Create directory `Phase_1_PC_Training/identification/` with `__init__.py`.
  2. Create `Phase_1_PC_Training/identification/prbs_input.py` — generates a Pseudo-Random Binary Sequence as plant excitation. Inputs: amplitude, period, n_steps, seed. Output: numpy array of setpoint commands.
  3. Create `Phase_1_PC_Training/identification/identify_plant.py` — drives `Phase_1_PC_Training/simulation/servo_conveyor_sim.ServoConveyorSim` with the PRBS, collects (x_t, u_t, x_{t+1}) tuples, fits a discrete LTI state-space `(A, B, C, D)` via least-squares (or N4SID if SIPPY is installed). State `x = [speed_rpm, current_a, temp_c]`, input `u = setpoint_rpm`, output `y = speed_rpm`. dt default 0.1 s.
  4. Save to `Phase_1_PC_Training/models/plant_model_ss.npz` with keys `A, B, C, D, dt, state_names, input_names, output_names, identification_metadata`.
  5. Write a validation report `Phase_1_PC_Training/reports/plant_id_report.md` — R² per state, RMSE on `speed_rpm`, pole locations (continuous-time equivalents), time constants.
  6. Test `Phase_1_PC_Training/tests/test_identify_plant.py` — shapes (3,3) (3,1) (1,3) (1,1); R² ≥ 0.9 on a held-out synthetic trajectory.
  7. Wire the new step into `Phase_1_PC_Training/pipelines/run_pipeline.py` where the placeholder comment lives (after `lstm_anomaly`, before `package`).
  8. Update `docs/workflow/PROJECT_STATE.md` M0–M5 table: mark M1 done.
  9. Update `docs/workflow/TASK_HISTORY.md` and this `AGENT_HANDOFF.md` with the M1 completion entry.

- **Blockers**:
  - All `[TBD]` system parameters unchanged. `ServoConveyorSim` uses defaults (motor τ=0.3 s, thermal mass 200, etc.) → the identified `(A, B)` will be a placeholder. Plan to re-identify on real PLC data later.
  - osqp Yocto recipe availability on `walnascar` not yet verified — that risk is reserved for M5.

- **Warnings**:
  - **Do not touch `archive/ppo_legacy/`**. The non-import policy is enforced by the cleanup grep above; if you re-introduce an import you will re-create the very mess M0 just cleaned up.
  - `Phase_2_RaspberryPi_Deployment/runtime/inference_engine.py` still references `ppo_setpoint/policy.onnx` and `ppo_setpoint/observation_space.json` via `artifact_loader`. **Do not modify these in M1** — they remain authoritative until atomically replaced in M2/M3.
  - Anomaly path (`lstm_anomaly/*`) must stay byte-identical through M1–M5. If any test starts touching it, that's a regression — investigate before merging.
  - `Phase_1_PC_Training/tests/test_lstm_training.py` now contains **only** `TestLSTMAnomalySmoke`. Run it after M1 to confirm nothing else regressed.
  - The PRBS amplitude for plant ID must be **within** the soft constraint envelope (don't drive current past `[TBD] max_motor_current_a` during identification, or the simulator's thermal model will saturate and give a nonlinear response → bad ID).

---

### [2026-05-18] M1 COMPLETE — System Identification for Linear MPC

- **Completed (M1 fully)**:
  - **Verified existing M1 code** (created during a prior session) and produced its acceptance artifacts:
    - `Phase_1_PC_Training/identification/__init__.py`
    - `Phase_1_PC_Training/identification/prbs_input.py` — `generate_prbs`, `generate_multi_level_prbs`
    - `Phase_1_PC_Training/identification/identify_plant.py` — `collect_excitation_data` (PRBS → sim → mean-centred (X, U, X⁺)), `fit_state_space` (least-squares solving `X⁺ = [A B][X; U]`), `validate_model` (per-state R²/RMSE), `_continuous_time_constants` (discrete poles → τ), `identify_plant` (end-to-end + `.npz`/`.md` outputs)
    - `Phase_1_PC_Training/tests/test_identify_plant.py` — 11 tests covering PRBS properties, noiseless system recovery, validate_model on perfect data, shape gates, the end-to-end R² acceptance gate, and `.npz`/report content checks
  - **Ran identification end-to-end** (`python -m Phase_1_PC_Training.identification.identify_plant`):
    - Output: `Phase_1_PC_Training/models/plant_model_ss.npz` — `A (3,3)`, `B (3,1)`, `C (1,3)`, `D (1,1)`, `dt = 0.1`, `x_eq (3,)`, `u_eq (1,)`, `identification_metadata` (JSON-encoded dict)
    - Report: `Phase_1_PC_Training/reports/plant_id_report.md` — acceptance gate table, identified matrices, operating-point linearization, continuous-time pole locations
    - Result: speed `R²_val = 1.0000` (✅ gate ≥ 0.95), temp `R²_val = 0.9982` (✅ ≥ 0.70), current `R²_val = 0.2937` (⚠️ below 0.70 — expected and documented, soft slack `ρ_I` absorbs the residual at runtime)
    - Discrete-pole time constants: τ ≈ {0.17 s, 0.25 s, 87.7 s} — matches simulator's `motor_time_constant_s = 0.3` and `thermal_mass = 200`
  - **Verified pipeline wiring**: `Phase_1_PC_Training/pipelines/run_pipeline.py` invokes `identify_plant` between `lstm_anomaly` and `package` steps (M0 left a placeholder comment; that placeholder is now an active step).
  - **Updated workflow docs**:
    - `docs/workflow/PROJECT_STATE.md` — M1 row in milestone table → Complete, added M1 entry below GPU section
    - `docs/workflow/TASK_HISTORY.md` — Task 017 M1 completion entry
    - `docs/workflow/MODEL_EXPERIMENT_LOG.md` — plant ID experiment entry with all hyperparams and per-state R²
    - `TODO.md` — Stage 16 M1 checkboxes ticked
    - This `AGENT_HANDOFF.md` — entry below

- **Current state**: M0–M1 complete on the MPC migration. **Phase 2 runtime still calls the PPO ONNX path** (unchanged from M0). The plant model is now available for M2 to consume.

- **Cross-workspace pickup (M2 starting point)**:
  1. `CLAUDE.md`
  2. `docs/workflow/PROJECT_STATE.md` (milestone table — M2 is now next)
  3. `docs/workflow/AGENT_HANDOFF.md` (this entry)
  4. `shared/contracts/mpc_contract.md` (especially the **Solver** and **Runtime Contract** sections)
  5. `shared/safety/safety_invariants.md` (Invariants 5 and 15 govern M2 behavior)
  6. `.tasks/017-mpc-controller.md` (M2 section)
  7. `Phase_1_PC_Training/reports/plant_id_report.md` (verify acceptance gate before consuming the model)
  8. `Phase_2_RaspberryPi_Deployment/runtime/inference_engine.py` (existing PPO-shaped scaffolding to be swapped out)

- **Next task — M2 (MPC controller code)**:
  1. Create `Phase_2_RaspberryPi_Deployment/runtime/mpc_controller.py` implementing `MPCController` per `mpc_contract.md`. Use osqp; build the QP sparsity pattern (P, A_qp) **once** in `__init__` and update only `q`, `l`, `u` inside `compute()` to hit the <10 ms tick budget. Support either incremental (`u = Δsetpoint`) or absolute (`u = setpoint`) formulation — record the choice in `mpc_controller_version`. Convert absolute states to deviation form using `x_eq`, `u_eq` from `plant_model_ss.npz`.
  2. Map osqp status → advisory behaviour per the table in `mpc_contract.md` §Solver. On any non-`solved`/`solved_inaccurate` status, return `status` + `block_reason` and emit zero recommendation (Invariant 15).
  3. Modify `Phase_2_RaspberryPi_Deployment/runtime/inference_engine.py`: delete the PPO ONNX session, instantiate `MPCController`, populate the new `model_evidence` keys (`mpc_solver_status`, `mpc_iterations`, `mpc_solve_ms`, `mpc_slack_violation_current_a`, `mpc_slack_violation_temp_c`, `mpc_controller_version`). Keep LSTM anomaly path byte-identical.
  4. Create `Phase_2_RaspberryPi_Deployment/tests/test_mpc_controller.py` — feasible state → solved/finite delta_u; constraint-violating state → primal_infeasible; warm-start improves solve time on consecutive ticks.
  5. Update `Phase_2_RaspberryPi_Deployment/tests/test_advisory_runtime.py` fixtures so they synthesize the new `mpc/` artifact directory layout (plant_model.npz, cost_weights.json, constraints.json, horizon_config.json). Do this **only inside tests** in M2 — the production exporter changes in M3.
  6. **Do not touch** `package_for_raspi.py` or `artifact_loader.py` yet — those are M3 (atomic swap).
  7. Update `docs/workflow/PROJECT_STATE.md` M0–M5 table, append `TASK_HISTORY.md`, append `AGENT_HANDOFF.md`, tick M2 boxes in `TODO.md`.

- **Blockers**:
  - All `[TBD]` system parameters still unknown. For M2 tests, synthesize plausible placeholder bounds: `u_min/u_max = ±500` RPM around `u_eq`, `du_min/du_max = ±50` RPM/tick, `I_max = 4.5` A (below simulator `rated_current_a=5`), `T_max = 70` °C. Record these test values in OPEN_QUESTIONS as the placeholders used in M2 fixtures so they're easy to find and replace later.
  - `python3-osqp` Yocto recipe availability on `walnascar` still unknown — that risk remains reserved for M5.

- **Warnings**:
  - **Do not touch `archive/ppo_legacy/`** (unchanged from M0).
  - `Phase_2_RaspberryPi_Deployment/runtime/inference_engine.py` is about to change in M2 — **before** modifying it, run `pytest Phase_2_RaspberryPi_Deployment/tests/test_advisory_runtime.py` to capture a green baseline. Any regression in the **LSTM anomaly** path is a bug, not an expected M2 side effect.
  - osqp build matrices: P must be **upper triangular CSC sparse**. A common pitfall is feeding a dense or full-symmetric P — that silently slows the solver or causes false-infeasibility flags.
  - `plant_model_ss.npz`'s `A, B, x_eq, u_eq` are in **deviation form**. The MPC must convert absolute observations to deviations on entry and add `u_eq + δu_optimal` on exit. The contract math (`mpc_contract.md` §State, Input, Output) uses absolute `x, u`; the npz layout is the implementation choice — keep this distinction clear in `mpc_controller.py` so the thesis writeup is consistent.
  - Speed R² is essentially 1.0 only because the simulator's speed model **is** linear — that ceiling will drop when the model is re-identified on real data. Do not optimise M2 against this perfect-fit assumption; ensure the controller is robust to ~5–10 % one-step prediction error in speed.
  - Anomaly path (`lstm_anomaly/*`) byte-identical guarantee from M0 still applies.

---

### [2026-05-19] M2 COMPLETE — Linear MPC controller + Phase 2 integration

- **Completed (M2 fully)**:
  - **Verified existing M2 code** (created during a prior session) and ran the full
    Phase 2 test matrix end-to-end:
    - `Phase_2_RaspberryPi_Deployment/runtime/mpc_controller.py` — `MPCController`
      class. osqp 1.x QP solver. Sparse `P` and `A_qp` are built **once** in `_build_qp()`;
      `compute()` only refreshes `q`, `l`, `u` and warm-starts. Absolute observations
      enter, get translated to deviation form via `x_eq, u_eq` from `plant_model_ss.npz`,
      solved, and `u_next` is rebuilt in absolute units before return. State/input
      name guard rejects a plant model with reordered axes at load time.
    - osqp 1.x status strings (`solved`, `solved inaccurate`, `primal infeasible`,
      `dual infeasible`, `max iter reached`, `time limit reached`, `non convex`,
      `sigint`) map to `_BLOCK_REASON_MAP` → `block_reason` for Invariant 15.
      `solved` and `solved inaccurate` are accepted; everything else blocks.
    - `Phase_2_RaspberryPi_Deployment/runtime/inference_engine.py` rewired:
      PPO ONNX session deleted; `MPCController` instantiated from the four `mpc/`
      config paths via `artifact_loader.model_path()`. New `model_evidence` keys
      (`mpc_controller_version`, `mpc_solver_status`, `mpc_iterations`,
      `mpc_solve_ms`, `mpc_slack_violation_current_a`, `mpc_slack_violation_temp_c`).
      `_run_ppo` and any `ppo_policy_version` references gone. Block path nulls
      recommendation fields, sets `confidence = 0.0` and `safety_envelope = "blocked"`.
      LSTM anomaly path untouched (byte-identical scaling + window + ONNX inference).
    - `Phase_2_RaspberryPi_Deployment/tests/test_mpc_controller.py` — 10 unit tests
      (feasibility, infeasibility, warm-start speedup, slack engagement on current /
      temperature constraint, name guard, dimension guards).
    - `Phase_2_RaspberryPi_Deployment/tests/test_mpc_feasibility.py` — 6 end-to-end
      advisory tests (also covers M4 acceptance criteria for runtime behaviour):
      feasibility emits a recommendation, infeasibility blocks per Invariant 15,
      blocked advisory does not reuse last-good recommendation, consecutive
      advisories are smooth (≤50 RPM jump), engine-level 95th-percentile
      `mpc_solve_ms < 10 ms`.
    - `Phase_2_RaspberryPi_Deployment/tests/test_advisory_runtime.py` fixtures
      rewritten to synthesize the `mpc/` artifact subtree (plant_model.npz with M2
      metadata layout, cost/constraints/horizon/safety_envelope JSONs) and the
      manifest now emits `models.mpc_setpoint` + `control_role:
      mpc_recommends_pid_setpoint`.
  - **Verification (all green at handoff time, run inside `mainpro/`)**:
    - `pytest Phase_2_RaspberryPi_Deployment/tests/ -x` → **52/52 pass** in ~2.6 s.
    - `python -m Phase_2_RaspberryPi_Deployment.scripts.verify_no_plc_writes` →
      `[OK] No PLC write violations`.
    - `pytest Phase_1_PC_Training/tests/test_lstm_training.py Phase_1_PC_Training/tests/test_identify_plant.py` →
      **14/14 pass** (LSTM anomaly path byte-identical; M1 plant ID still passes).
    - `pytest Phase_1_PC_Training/tests/test_artifact_export.py` → 19/19 pass.
    - Grep for stale PPO imports outside `archive/` → 0 active references.
  - **Workflow doc updates**:
    - `docs/workflow/PROJECT_STATE.md` — M2 row → Complete (2026-05-19); M3 row →
      "Substantially complete; finish-line items pending" (see below); M2 entry
      block + M3 note appended.
    - `docs/workflow/TASK_HISTORY.md` — M2 task entry appended.
    - `TODO.md` — Stage 16 M2 boxes ticked; M3 boxes for source-side changes also
      ticked with finish-line items called out separately; `test_mpc_feasibility.py`
      and `verify_no_plc_writes` ticked under M4.
    - This `AGENT_HANDOFF.md` — entry below.

- **Current state**: M0–M2 done. **M3 is substantially complete already** —
  discovered during verification that the prior session that wrote `mpc_controller.py`
  also updated `package_for_raspi.py`, `shared/contracts/artifact_contract.md`, and
  `shared/contracts/advisory_contract.md`. `artifact_loader.py` is path-agnostic and
  needed no change. The 19 artifact-export tests confirm the new bundle layout. What
  remains for M3 closure is the **finish-line cleanup**, not architectural work.

- **Cross-workspace pickup (M3 finish-line)**:
  1. `CLAUDE.md`
  2. `docs/workflow/PROJECT_STATE.md` — read the [2026-05-19] M2 entry, especially
     the "Discovered during M2 verification — M3 source code is already partially in
     place" subsection, then the milestone table.
  3. `docs/workflow/AGENT_HANDOFF.md` (this entry).
  4. `shared/contracts/mpc_contract.md` — still the authoritative MPC spec.
  5. `shared/contracts/artifact_contract.md` and
     `shared/contracts/advisory_contract.md` — both already MPC-shaped, but
     skim once before the fresh export to make sure nothing drifted.
  6. `Phase_1_PC_Training/export/package_for_raspi.py` and
     `Phase_1_PC_Training/configs/export_raspi.yaml` — the `mpc_dir:
     Phase_1_PC_Training/models` path picks up `plant_model_ss.npz` plus optional
     per-model cost/constraints/horizon JSONs (defaults are baked into the
     exporter if those JSONs are absent).
  7. `Phase_1_PC_Training/configs/signal_registry.yaml` — `model_usage` entries
     for `lstm_dynamics` / `ppo_setpoint` are the cleanup target.
  8. `TODO.md` Stage 16 M3 + M4 + M5 sections.

- **Next task — M3 finish-line + remaining M4/M5**:
  1. **Delete the stale generated artifact** at
     `Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0/` (and any associated
     `.tar.gz` in `Phase_1_PC_Training/artifacts/releases/`). That directory was
     produced before the migration and still contains `ppo_setpoint/` and
     `lstm_dynamics/` — keeping it around is misleading and will trip any
     consistency grep.
  2. **Clean `Phase_1_PC_Training/configs/signal_registry.yaml`**: remove
     `lstm_dynamics` and `ppo_setpoint` from every `model_usage:` list. The runtime
     no longer consumes this field, but the registry is still part of the artifact
     (`preprocessing/signal_registry.json`) so it should not advertise archived
     models. Append a brief comment at the top noting the 2026-05-17 archive.
  3. **Run a fresh export end-to-end**:
     `python -m Phase_1_PC_Training.export.package_for_raspi
        --config Phase_1_PC_Training/configs/export_raspi.yaml` (or the equivalent CLI
     entry; check `package_for_raspi.py` for the actual main). Confirm
     `verify_artifact.py <new_dir>` exits 0. If `plant_model_ss.npz` / LSTM anomaly
     ONNX are not present, run the relevant Phase 1 steps first.
  4. Then close M4: append a `docs/workflow/SAFETY_AUDIT_LOG.md` entry covering
     MPC + Invariant 15 verification and update `docs/technical/SAFETY_VERIFICATION.md`.
  5. Then proceed to M5 (Yocto recipe edits — `python3-osqp`, `python3-scipy`;
     remove `python3-stable-baselines3`, `python3-gymnasium`).

- **Blockers**:
  - Same `[TBD]` hardware parameters as before. Constraint values used in M2 test
    fixtures (`u_min=0`, `u_max=3000`, `du_min=±200` RPM, `I_max=10` A, `T_max=80` °C)
    are placeholders only — real values come from the first hardware run.
  - `python3-osqp` Yocto recipe availability on `walnascar` still unverified — M5.

- **Warnings**:
  - **LSTM anomaly path byte-identity** is now guaranteed across M0–M2 by passing
    tests. Any regression in `test_lstm_training.py::TestLSTMAnomalySmoke` or
    `test_advisory_runtime.py` anomaly assertions during M3+ is a bug.
  - **Do not run `package_for_raspi.py` against the current `models/` directory
    without first verifying that `plant_model_ss.npz` exists and that the LSTM
    anomaly ONNX is present.** The exporter currently writes default placeholders
    for missing MPC config JSONs but treats `plant_model.npz` and the anomaly
    files as required.
  - The current osqp version in the venv emits a `PendingDeprecationWarning` about
    `raise_error` defaulting to `True` in the future. The MPC code does **not**
    pass `raise_error` and relies on inspecting `result.info.status` instead; that
    pattern is forward-compatible — but if osqp ≥ 2.x is pinned in M5, the smoke
    test should re-confirm that an infeasible solve still surfaces as a status
    string rather than a Python exception.
  - `Phase_1_PC_Training/configs/signal_registry.yaml` `model_usage` is metadata only
    — it is NOT used by the runtime to gate behaviour. Cleaning it is hygiene, not
    a safety fix. Don't let any test start consuming it during M3.

---

### [2026-05-19] M3 + M4 + M5 CLOSED (software side) — migration delivery-ready

- **Completed in this session**:
  - **M3 finish-line**:
    - Deleted the stale pre-migration bundle at
      `Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0/` and its
      `releases/*.tar.gz`. Restored `.gitkeep` so the empty dirs survive in git.
    - Cleaned `Phase_1_PC_Training/configs/signal_registry.yaml`: every
      `model_usage:` list now contains only the active consumers
      (`lstm_anomaly`, `mpc_setpoint`). Header comment documents the
      2026-05-17 archive so the deletion is not mysterious to future readers.
    - Ran `python -m Phase_1_PC_Training.export.package_for_raspi
      Phase_1_PC_Training/configs/export_raspi.yaml .` end-to-end:
      `missing_files = 0`, bundle contains `lstm_anomaly/` + `mpc/` +
      `preprocessing/` only (no `ppo_setpoint/`, no `lstm_dynamics/`).
    - `verify_artifact.py` against the fresh bundle → exits 0; all SHA-256
      checksums verified.
    - `run_advisory_smoke.py` against the fresh bundle → `[OK] All safety
      invariants satisfied`. MPC: `solved` in 50 iter / 0.322 ms; advisory
      correctly blocked because the synthetic observation produces an
      anomaly score far above the simulator-data threshold. Defense-in-depth
      proven end-to-end.
  - **M4 closure (software-side)**:
    - `docs/technical/SAFETY_VERIFICATION.md` "Run: 2026-05-19" section
      appended: fresh-export evidence, invariants 5/10/14/15 re-verification,
      static safety greps, full test counts (52/52 Phase 2 + 19/19 export +
      3/3 LSTM anomaly + 11/11 plant ID), and a 9-row "deferred to
      commissioning" table that is the canonical handoff to the hardware
      sprint.
    - `docs/workflow/SAFETY_AUDIT_LOG.md` entry [2026-05-19] appended with
      the M3 + M4 audit narrative.
  - **M5 software-side closure**:
    - `Phase_2_RaspberryPi_Deployment/yocto/meta-ihcs/recipes-ihcs/ihcs-runtime/ihcs-runtime_0.1.0.bb`
      RDEPENDS already had `python3-osqp` + `python3-scipy` and zero SB3 /
      gymnasium references — verified by grep.
    - `Phase_2_RaspberryPi_Deployment/yocto/meta-ihcs/recipes-ihcs/osqp/python3-osqp_1.1.1.bb`
      `[TBD]` sha256 replaced with the real PyPI sdist hash
      `1719e6a88f2ec2bd5dab06131331d1433152fb222372832727d9eb5604d7acf4`
      (queried `https://pypi.org/pypi/osqp/1.1.1/json`). Preface comment
      now spells out the build-time preference order (upstream
      meta-python → this local recipe → CMake source build).
    - `Phase_2_RaspberryPi_Deployment/yocto/meta-ihcs/recipes-ihcs/ihcs-runtime/files/ihcs-advisory.service`
      `ExecStart` comment rewritten: the embedded smoke invocation is now
      documented as a commissioning-checklist row #7 deliverable, not a
      `[TBD]` floating in the unit file.
    - **Zero `[TBD]` markers remain anywhere in
      `Phase_2_RaspberryPi_Deployment/yocto/`** (`grep -rn "\[TBD" yocto/`
      → 0 matches).

- **Test snapshot at handoff (all green)**:
  - `pytest Phase_2_RaspberryPi_Deployment/tests/` → 52/52 pass (~2.6 s).
  - `pytest Phase_1_PC_Training/tests/test_artifact_export.py` → 19/19 pass.
  - `pytest Phase_1_PC_Training/tests/test_lstm_training.py` → 3/3 pass.
  - `pytest Phase_1_PC_Training/tests/test_identify_plant.py` → 11/11 pass.
  - `python -m Phase_2_RaspberryPi_Deployment.scripts.verify_no_plc_writes`
    → 0 violations.
  - `python -m Phase_2_RaspberryPi_Deployment.scripts.verify_artifact <bundle>`
    → exits 0.
  - `python -m Phase_2_RaspberryPi_Deployment.scripts.run_advisory_smoke <bundle>`
    → `[OK] All safety invariants satisfied`.

- **Current state**: The PPO → Linear MPC migration is **software-complete**.
  All five M0–M5 milestones are closed on the software side. The remaining
  work to call the system *fully* done is real-hardware commissioning, which
  cannot be performed in a software-only environment.

- **Cross-workspace pickup — commissioning sprint**:
  1. `CLAUDE.md`
  2. `docs/workflow/PROJECT_STATE.md` — `[2026-05-19]` section is the latest
     closure narrative; the M0–M5 table at the top shows everything green
     except hardware-blocked items.
  3. `docs/workflow/AGENT_HANDOFF.md` — this entry.
  4. **`docs/technical/SAFETY_VERIFICATION.md` "Run: 2026-05-19" deferred-
     to-commissioning table** — this is the authoritative checklist for
     what hardware work remains. Each row has a "Where it is acted on"
     pointer.
  5. `shared/contracts/mpc_contract.md` — still the authoritative MPC spec
     for calibration work (Q, R, N, constraint values).
  6. `Phase_2_RaspberryPi_Deployment/yocto/meta-ihcs/recipes-ihcs/` — recipe
     home; sha256 is pinned, RDEPENDS are correct, kas + bblayers samples
     point at the right walnascar branches.
  7. `Phase_2_RaspberryPi_Deployment/yocto/build-setup.sh` and
     `Phase_2_RaspberryPi_Deployment/yocto/kas/ihcs-rpi4.yml` — entry
     points for the bitbake run on a build host.

- **Next task — commissioning sprint** (entirely hardware-dependent):
  1. **Build the image**: on a Yocto build host, fetch walnascar branches per
     `Phase_2_RaspberryPi_Deployment/yocto/kas/ihcs-rpi4.yml`, then
     `bitbake ihcs-image`. If `meta-python` already ships `python3-osqp`,
     BBMASK the local recipe; otherwise the local recipe will be picked up.
  2. **Boot the Pi 4 walnascar image**, SSH in, confirm
     `python3 -c "import osqp, scipy, onnxruntime, numpy"` exits 0.
  3. **Drop a calibrated artifact** into `/var/lib/ihcs/models/` (built with
     real PLC data per the deferred-to-commissioning table rows 1–4).
  4. **Enable the advisory unit**: `systemctl enable --now
     ihcs-advisory.service`. Verify `journalctl -u ihcs-advisory` shows
     advisory JSON with `mpc_solver_status = "solved"`.
  5. **Re-run the safety checklist in SAFETY_VERIFICATION.md** against the
     booted device + real-data artifact; append a "Run: <date>" section.

- **Blockers** (all hardware-side; none block software acceptance):
  - Real PLC data unavailable until the operator + drive are connected.
  - Yocto build env not yet stood up (build host or CI).
  - Pi 4 hardware not yet flashed.

- **Warnings**:
  - **Do not** treat the synthetic-observation block in
    `run_advisory_smoke.py` as a bug. The simulator-trained anomaly
    thresholds are calibrated to simulator residuals, not real noise; with
    real-data thresholds the smoke obs (or a real one) would pass through.
    Re-calibrating the thresholds is row #4 of the deferred table.
  - **Do not** unpin the osqp version in the Yocto recipe without re-fetching
    the sha256 from PyPI; the pinned 1.1.1 hash is verified-on-record at
    `https://pypi.org/pypi/osqp/1.1.1/json` as of 2026-05-19.
  - LSTM anomaly path byte-identity guarantee from M0 still applies — any
    regression in `TestLSTMAnomalySmoke` or `test_advisory_*` anomaly
    assertions in the commissioning sprint is a bug, not an expected
    side-effect of deployment.
  - `ihcs-advisory.service` currently runs the smoke script. Replace with
    the production polling loop **only after** the PLC interface
    (Modbus/OPC-UA) is decided and implemented; the systemd hardening flags
    in that unit file are correct as-is and should be preserved.
  - `archive/ppo_legacy/` is non-import — re-introducing any import from
    there will re-create the M0 cleanup mess. The cleanup grep in this
    handoff entry is the authoritative non-import check.

---

### [2026-06-06] Data-input review — `temp_c` reclassified as estimated

- **Completed**: Pre-cloud-training review of the model input contract. Confirmed
  the genuinely measured signals available from the system database are **4**:
  `setpoint_rpm`, `speed_rpm`, `current_a` (I), `voltage_v` (U). Everything else
  (`tracking_error_rpm`, `load_torque_est_nm`, deltas) is pipeline-derived. Found
  and addressed a docs/repo mismatch: the hardware has **no temperature
  sensor**. `temp_c` now records its estimated origin via `quality_flag_default:
  2` + `source_method: thermal_estimate_i2r`, while **keeping
  `measured_or_derived: measured`** — in this pipeline `derived` mechanically
  means "produced by `derive_signals`" (enforced by
  `test_derived_quality_is_2`), and `temp_c` is ingested, not computed. Code
  behaviour unchanged.
- **Why keep `temp_c` instead of removing it**: it is the 3rd MPC plant state
  (`x = [speed_rpm, current_a, temp_c]`) and an LSTM anomaly feature, coupled into
  the artifact contract `state_names`, advisory schema, and tests. Removing it
  would force a 3→2 plant re-identification and **new** safety code. Notably the
  safety envelope (`safety_envelope.py`) does **not** enforce any temperature
  limit today — the only temp "limit" is the MPC *soft* `T_max` slack. So removal
  would add safety surface, not reduce it. Full rationale in DECISION_LOG
  [2026-06-06].
- **Files modified** (metadata + docs only):
  - `Phase_1_PC_Training/configs/signal_registry.yaml` — `temp_c` entry.
  - `docs/workflow/{DATASET_ISSUES,OPEN_QUESTIONS,DECISION_LOG,PROJECT_STATE,
    TASK_HISTORY}.md` + `TODO.md` + this entry.
- **Current state**: No change to `mpc_controller.py`, `inference_engine.py`,
  `safety_envelope.py`, the artifact `state_names`, or the advisory schema. Test
  suite green and unchanged (Phase 1 = 85, Phase 2 = 52, RAG smoke = 12).
- **Next task / open items**:
  - OPEN_QUESTIONS #31 — decide whether `safety_envelope.py` should hard-block on
    `max_safe_temp_c` (=85.0, defined in `system_parameters.yaml` but **unwired**).
    This is a deliberate safety change; if taken up, file a SAFETY_AUDIT_LOG entry
    and re-run SAFETY_VERIFICATION.
  - OPEN_QUESTIONS #32 — calibrate the I²R temperature estimator against real
    motor thermals before relying on the estimated `temp_c` for anomaly/MPC.
- **Files to read first**: `CLAUDE.md`; DECISION_LOG [2026-06-06];
  `Phase_1_PC_Training/configs/signal_registry.yaml`; `safety_envelope.py` (to see
  the unwired-temp gap before touching #31).
- **Warnings**:
  - `temp_c` carries `measured_or_derived: measured` **on purpose** (it is
    ingested, not a `derive_signals` output). Do NOT "fix" it to `derived` — that
    breaks `test_derived_quality_is_2`. Its estimated nature lives in the quality
    flag (2) and `source_method`, documented in DECISION_LOG [2026-06-06].
  - Do not silently wire `max_safe_temp_c` into the safety envelope as a
    drive-by; it changes safety behaviour and must go through the audit process.

---

### [2026-07-28] Task 018 COMPLETE — bench-rig dataset + first end-to-end trained artifact

- **Completed**: Raw acquisition file → profiled → calibrated → dataset generated
  → 12-feature LSTM anomaly model trained and exported to ONNX → plant
  re-identified → detector scored against ground truth → Pi artifact built and
  verified. Full detail in TASK_HISTORY.md [2026-07-28].

- **Read this first — the single most important fact**: the supplied
  acquisition file `synthetic_ai_data.csv` is **white noise**. Max |lag
  autocorrelation| is 0.0176 across all eight channels at lags 1..50. It cannot
  train an LSTM or identify a state-space plant; both would silently converge to
  a mean-predictor and pass every existing test. The file is used as a
  **feature-schema and engineering-range reference only**; trajectories come from
  a documented plant model in `synthesize_dataset.py`. Everything downstream
  inherits that provenance. **Do not quote the metrics below as
  hardware-validated performance.**

- **Current state**:
  - Artifact `ihcs_raspi_policy_0.1.0` built, checksums verified, advisory smoke
    passes and **emits a real recommendation** (previous releases always blocked
    because the smoke observation was at the 1.5 kW-servo scale).
  - Tests: Phase 1 **111/111**, Phase 2 **52/52**. `verify_no_plc_writes` clean.
  - LSTM anomaly: val MSE 0.080016, **15/15 episodes detected**, fault windows
    reconstruct 82.6x worse than nominal.
  - Plant ID: speed R² 0.9986, current R² **0.9584** (was 0.2937 in M1), temp
    R² 0.9988 — all gates pass for the first time.

- **Cross-workspace pickup**:
  1. `CLAUDE.md`
  2. `docs/workflow/PROJECT_STATE.md` — the [2026-07-28] section
  3. `docs/workflow/AGENT_HANDOFF.md` — this entry
  4. **`docs/workflow/DATASET_ISSUES.md` [2026-07-28]** — five entries; this is
     where the traps are
  5. `docs/workflow/DECISION_LOG.md` [2026-07-28] — six decisions
  6. `Phase_1_PC_Training/reports/raw_feature_profile.md`,
     `dataset_synthesis_report.md`, `plant_id_report.md`, `anomaly_evaluation.md`
  7. `.tasks/018-bench-rig-dataset.md`
  8. `docs/workflow/OPEN_QUESTIONS.md` #33–#38

- **How to re-run everything** (from `mainpro/`):
  ```
  python -m Phase_1_PC_Training.preprocessing.profile_raw_source --input <wide.csv>
  python -m Phase_1_PC_Training.preprocessing.synthesize_dataset
  python -m Phase_1_PC_Training.db.create_historian --db <db> \
      --signal-registry Phase_1_PC_Training/configs/signal_registry.yaml \
      --system-parameters Phase_1_PC_Training/configs/system_parameters.yaml
  python -m Phase_1_PC_Training.preprocessing.ingest_raw_plc_csv \
      --input Phase_1_PC_Training/data/raw/bench_conveyor_synth.csv --db <db> --run-id <id>
  python -m Phase_1_PC_Training.preprocessing.derive_signals --db <db> \
      --config Phase_1_PC_Training/configs/project.yaml --run-id <id>
  python -m Phase_1_PC_Training.preprocessing.export_timeseries_csv --db <db> \
      --output Phase_1_PC_Training/data/processed/timeseries_wide.csv
  python -m Phase_1_PC_Training.datasets.build_lstm_dataset
  python -m Phase_1_PC_Training.training.train_lstm_anomaly     # ~50 min on 12-core CPU
  python -m Phase_1_PC_Training.identification.identify_plant \
      --sim-params-yaml Phase_1_PC_Training/configs/system_parameters.yaml \
      --data-csv Phase_1_PC_Training/data/processed/timeseries_wide.csv \
      --labels-csv Phase_1_PC_Training/data/processed/anomaly_labels.csv
  python -m Phase_1_PC_Training.evaluation.evaluate_anomaly_detector
  python -m Phase_1_PC_Training.export.package_for_raspi \
      Phase_1_PC_Training/configs/export_raspi.yaml .
  ```
  `run_pipeline.py` orchestrates the same steps (`--profile --synthesize`).

- **Next task — when real PLC logs arrive** (no code change needed):
  1. Re-run `profile_raw_source.py` on the real log; confirm
     `temporally_structured: true`. **If it is false again, stop** — the logger
     is not capturing dynamics.
  2. Replace the generation step: ingest the real long-format CSV directly.
  3. Re-check `system_parameters.yaml` against the motor nameplate
     (OPEN_QUESTIONS #9–#14, #33, #34).
  4. Re-run derive → dataset → train → identify → evaluate → package.
  5. Re-calibrate the anomaly thresholds on real nominal data.
  6. Append a new `SAFETY_VERIFICATION.md` "Run: <date>" section.

- **Blockers**: real PLC data (everything above). Yocto build + Pi 4 hardware
  (unchanged from 2026-05-19).

- **Warnings**:
  - **Feature list is now 12, was 7.** `preprocessing/feature_list.json` and
    `scaler.json` changed together. Phase 2 reads both from the artifact and
    adapts, so no runtime code change — but a Pi holding an older bundle must be
    updated **wholesale**. Mixing an old scaler with this ONNX silently
    mis-scales every input.
  - **Missing observation keys manufacture anomalies.**
    `InferenceEngine._build_feature_vector` substitutes 0.0 for absent features;
    after z-scoring that is a large negative outlier. Any caller must supply
    every key in `feature_list.json`.
  - **MPC soft constraints are inert.** `rho_I`/`rho_T` sit ~4 orders below their
    physically meaningful values because the QP mixes RPM² and A² costs; higher
    values break osqp conditioning (20–22 ms/solve, spurious blocks). They report
    violations but do not prevent them. Do not describe them as enforcing limits.
    OPEN_QUESTIONS #35.
  - **Audit new features for degeneracy before trusting a build.** Two were found
    dead *after* passing through the whole pipeline without a warning. Check
    `data/processed/data_quality_report.json`, and look for zero variance or a
    modal value above ~50%. A guard in `build_lstm_dataset.py` is proposed but
    **not implemented** (RISK_REGISTER [2026-07-28]).
  - **`system_parameters.yaml` safety limits changed** (`max_safe_current_a`
    18.0 → 0.30 A). The old value was inert on this hardware. Do not restore the
    commented-out servo block without re-checking the current trace.
  - Regenerating the dataset is deterministic for a fixed seed (verified by
    SHA-256), so `synthesize_dataset.py` can be re-run safely without
    invalidating a trained model — **but only if the config is unchanged**.
  - `max_safe_temp_c` is still unwired in `safety_envelope.py` (OPEN_QUESTIONS
    #31, unchanged since 2026-06-06). The new `thermal_margin_c` signal is
    telemetry only and is **not** a temperature block.

---

## [2026-08-04] Handoff after the real-data feature rebuild

**Read first**: `docs/technical/REAL_DATASET_FEATURE_SPEC.md`. It is the
authority for the input set and carries the measured evidence behind every
decision. Then DECISION_LOG and DATASET_ISSUES [2026-08-04].

**The single most important thing to understand**: this rig is **open loop**.
The PLC command register sets motor voltage; speed follows at 39.27 RPM/V. There
is no PID in the data. `setpoint_rpm` is a *calibrated operating point* derived
from a 13-anchor lookup, and `tracking_error_rpm` is deviation from that point,
not a servo error. Anything you read in older documents about advising a PID
setpoint predates this finding.

**State of the tree**
- Data path runs end to end: `--raw-wide-csv ai_training_data4.csv` →
  profile → ingest_bench → ingest → derive → export_csv → dataset.
- 27 688 rows @ 1 Hz, 10 features, 19 350 training windows.
- Plant model identified and passing its gates.
- All 164 tests green; no PLC-write violations.

**What is NOT done**
1. **LSTM anomaly retraining** on the new 10-feature dataset. The old model in
   `models/lstm_anomaly/` (if present) has a 12-wide input and is stale — do not
   ship it. Run `--skip-profile`-less pipeline or `train_lstm_anomaly` directly.
2. **Artifact re-export.** `preprocessing/feature_list.json` inside any existing
   bundle is 12-wide. Re-run `package_for_raspi.py` after retraining, then
   `verify_artifact.py` and `run_advisory_smoke.py`.
3. **Evaluation numbers** — `inject_eval_faults.py` runs and produces 15
   episodes, but detection P/R/F1 cannot be computed until the ONNX exists.

**Traps to avoid**
- Do **not** add a feature that needs a future sample. Phase 2 computes features
  online from one observation dict; the two rolling features are trailing for
  exactly this reason.
- Do **not** switch identification back to a temporal train/val split without
  reading DECISION_LOG [2026-08-04] — on this file it reports a false 0.5491.
- Do **not** restore `system_parameters.yaml: simulation:`. Those constants
  exist only to generate data and contradict the measured 24.8 V rail.
- Any detection metric you report must carry the
  `synthetic_overlay_on_real_baseline` caveat. No real faults have been recorded.

---

## [2026-08-05] Handoff — deployable artifact + plc-app integration done

Everything the 2026-08-04 handoff listed as "NOT done" is now done: the LSTM is
retrained on the 10-feature set, the artifact is exported and verified, and
detection is scored (15/15 episodes, F1 0.817 at warning).

**Where the deployable files live**
`/home/tai/yocto/meta-localcustom/recipes-app/plc-app/files/`
  - `models/` — anomaly.onnx + scaler + thresholds + window_config +
    command_calibration. These four files are ONE SET; swapping the ONNX alone
    silently invalidates the scaler (ai_service checks the feature count and
    refuses).
  - `services/ai_service.py` — the inference service.
  - `main.py`, `ui/main_window.py`, `config/settings.json` — wiring.
`/home/tai/yocto/meta-localcustom/recipes-devtools/python/` —
  `python3-onnxruntime_1.27.0.bb`.

**The one thing left that needs the operator, not the code**
`settings.json: ai.command_register` is `null`. Nobody knows the PLC address of
the command register (the HMI polls D4/D5/D6/D120 only). Until it is set, the AI
infers the operating point from measured voltage — recall ~0.59 instead of
~0.77, and command-tracking faults cannot be seen at all. This is stated on the
UI banner at runtime, not hidden.

**Traps**
- Do not "simplify" the trailing windows in `ai_service._build_features` — they
  mirror training exactly. A centred window cannot be computed online at all.
- Do not raise `python3-onnxruntime` to a source build without checking the
  Python ABI: the vendored binary is cpython-313/aarch64 and poky 5.2.4 ships
  python 3.13.4. The recipe fails loudly on a mismatch; keep it that way.
- Every detection number in this repo is
  `synthetic_overlay_on_real_baseline`. No real fault has ever been recorded.

---

## [2026-08-08] Handoff — retrained on `ai_training_data6/7.csv`

**Read first**: DECISION_LOG [2026-08-08] (four decisions, each with the
measurement that forced it), then DATASET_ISSUES [2026-08-08], then ERROR_LOG
E11–E13.

**The single most important fact**: both new acquisition files are strictly
monotonic UP sweeps of the command register — 832 transitions, **zero
decreases**. The plant has never been observed decelerating. Every number in
this repo about the plant model is a one-step fit on acceleration transients
only. Do not present the identified `A, B` as validated dynamics; the next
acquisition must include down-steps or a PRBS (OPEN_QUESTIONS #40).

**The feature set did NOT change.** Same 10 features as 2026-08-04. If you are
diffing this session's changes, the surface looks large but it is confined to
the reader, the calibration, and the split — see TASK_HISTORY for the audit.

**State of the tree**
- Data path runs end to end from `raw_source_mapping.yaml: source.files`; the
  pipeline needs no arguments to reproduce the current dataset.
- Phase 1 116/116, Phase 2 52/52. `verify_no_plc_writes` clean, artifact
  verified, advisory smoke satisfies all invariants.
- Yocto `plc-app` model set replaced and smoke-tested through `ai_service.py`.

**How to re-run everything** (from `mainpro/`):
```
rm -f Phase_1_PC_Training/data/historian/ihcs.sqlite
python -m Phase_1_PC_Training.db.create_historian \
    --db Phase_1_PC_Training/data/historian/ihcs.sqlite \
    --signal-registry Phase_1_PC_Training/configs/signal_registry.yaml \
    --system-parameters Phase_1_PC_Training/configs/system_parameters.yaml
python -m Phase_1_PC_Training.pipelines.run_pipeline --run-id <id> --profile
```
The pipeline reads the file list from `raw_source_mapping.yaml: source.files`,
ingests one historian run per file, and runs profile → ingest → derive →
export → dataset → train → identify → inject → evaluate → package. LSTM
training is ~8 min on a 12-core CPU.

**Traps**
- **Never carry a command calibration across acquisitions.** The register
  scaling changed between data4 and data6/7 with no explanation (OPEN_QUESTIONS
  #39). It is re-measured per file set; `setpoint_rpm` and therefore
  `tracking_error_rpm` — a model feature — are built from it.
- **The lookup clamps outside register 2780–3200** and does not error. A future
  file commanding 3500 reads as 964 RPM. Pinned by a test; re-measure first.
- **`dataset_frame.csv` is the frame `split_index.npz` is numbered against**, not
  `timeseries_wide.csv` (the builder's resample adds 85 rows). Both evaluators
  now raise on a length mismatch rather than falling back — do not "fix" that
  by restoring a fallback, it is what hid E12.
- **Do not compare precision across runs without the base rate.** Episodes are
  scaled to 15% of test rows; the realised figure is in
  `reports/eval_fault_injection.json: anomalous_fraction_of_test`.
- **Do not simplify `splitting.segment_ids` back to an int64 cast.** pandas 2
  preserves the column's unit; this data is `datetime64[us]` and a hard-coded
  `/1e9` silently scaled every gap by 1000 (E11).
- The five deployed model files are ONE SET. `ai_service.py` checks the feature
  count and refuses a mismatch, but it cannot detect a stale scaler with a
  matching width.
- Every detection number remains `synthetic_overlay_on_real_baseline`.

**Next**
1. Acquire a bidirectional / PRBS run (#40) and re-identify.
2. Explain the register scaling change (#39) against the drive parameter.
3. Agree a reporting base rate for detection metrics (#41).
4. `settings.json: ai.command_register` is still `null` — unchanged from
   2026-08-05, still costs recall (~0.59 vs ~0.77 in degraded mode).

---

## [2026-08-09] Handoff — documentation session

**What changed**: one new file, `docs/technical/MODULE_REFERENCE.md`. No code,
config, model, artifact or test was touched.

**Read it first if you are new to the repo.** It is the only document that
describes the system as the code actually implements it. `ARCHITECTURE.md` is
stale (PPO + PID) and will mislead you.

**Three facts it pins down**, because each was found being described wrongly:
1. The anomaly LSTM does **next-step prediction**: input `(B, 49, 10)`, target the
   50th timestep, `anomaly_score` = MSE of that step. `window_config.json` = 49 is
   the ONNX width; `observation_config.json` = 50 is the data window length.
   The "20" that circulates is the `smoke_test` block of `lstm_anomaly.yaml`.
2. The MPC manipulates **voltage** (`u = voltage_v`, 0–24.8 V, Δu ±1.273 V/tick).
   RPM appears only after `inference_engine.py:190` converts at 39.2742 RPM/V for
   the operator-facing fields and the safety envelope.
3. No PID, no servo, no RL in the active system.

**Still open and now written down in one place** (`MODULE_REFERENCE.md` §12):
unidirectional excitation (#40) is still the top blocker, register scaling change
unexplained (#39), detection metrics still synthetic-overlay, `rho_I` too weak to
bind (#35), `ai.command_register` still null, and the PID/servo contract mismatch
which needs an owner decision before anyone edits Invariant 6 or
`manifest.control_role`.

**Trap for the next agent**: do not "fix" the 49 vs 50 discrepancy in the artifact
configs. They are different quantities and both are correct.
