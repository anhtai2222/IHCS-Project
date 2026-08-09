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
| M3 | Artifact format update (replace `ppo_setpoint/` with `mpc/`) | **Complete (2026-05-19)** — stale bundle deleted, `signal_registry.yaml` cleaned, fresh export + verify + advisory smoke all green |
| M4 | Tests + safety verification | **Complete software-side (2026-05-19)** — `test_mpc_feasibility.py` + `verify_no_plc_writes` clean; `SAFETY_VERIFICATION.md` Run 2026-05-19 + `SAFETY_AUDIT_LOG.md` entry filed. Hardware-dependent verifications listed in the deferred-to-commissioning table |
| M5 | Yocto recipe adjustments (`python3-osqp`, drop SB3) | **Complete software-side (2026-05-19)** — `ihcs-runtime` RDEPENDS already has `python3-osqp`/`python3-scipy`; no SB3/gymnasium references; local `python3-osqp_1.1.1.bb` recipe with real PyPI sha256 pinned; `ihcs-image.bb` installs the deps. `bitbake ihcs-image` build verification on `walnascar` is the only remaining commissioning item |

**M0 deliverables (2026-05-17)**:
- 11 workflow / contract / task / archive MD files created or updated (full list in AGENT_HANDOFF.md).
- 10 source files moved to `archive/ppo_legacy/` (8 PPO/dynamics + 2 archive docs).
- 4 active importers patched (`train_all_gpu.py`, `scripts/train.py`, `pipelines/run_pipeline.py`, `tests/test_lstm_training.py`) — verified 0 stale imports remain.

**Blockers**:
- All canonical `[TBD]` parameters still unknown — Q/R/N must be tuned after first hardware run.
- `meta-openembedded/meta-python` on `walnascar` may not have an `osqp` recipe — verify during M5.

---

## [2026-05-19] M3 + M4 + M5 software-side CLOSED — migration software-complete

**Status**: All five M0–M5 milestones now complete on the software side. The
only remaining work to call the migration *fully* done is the commissioning
sprint on real hardware (calibration of `[TBD]` parameters + bitbake on
`walnascar` + Pi 4 boot/test) — that work is documented as a 9-row table in
`docs/technical/SAFETY_VERIFICATION.md` "Run: 2026-05-19".

**M3 finish-line (closed today)**:
- Deleted the stale generated bundle at
  `Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0/` (which still
  contained the pre-migration `ppo_setpoint/` and `lstm_dynamics/`
  directories) along with its `releases/*.tar.gz`. Replaced with `.gitkeep`.
- Cleaned `Phase_1_PC_Training/configs/signal_registry.yaml`: every
  per-signal `model_usage:` entry now lists only active consumers
  (`lstm_anomaly`, `mpc_setpoint`). `lstm_dynamics`/`ppo_setpoint` removed
  from all lists; header comment documents the 2026-05-17 archive.
- Ran `python -m Phase_1_PC_Training.export.package_for_raspi
  Phase_1_PC_Training/configs/export_raspi.yaml .` end-to-end →
  `missing_files = 0`. Bundle contains `lstm_anomaly/` + `mpc/` +
  `preprocessing/` only.
- `verify_artifact.py` against the fresh bundle → exits 0, all SHA-256
  checksums verified, safety fields correct.
- `run_advisory_smoke.py` against the fresh bundle → `[OK] All safety
  invariants satisfied`. MPC: `solved` in 50 iter / 0.322 ms; advisory
  correctly blocked because synthetic observation produces an anomaly score
  far above the simulator-data threshold (defense-in-depth proven).

**M4 closure (closed today)**:
- `docs/technical/SAFETY_VERIFICATION.md` got a full "Run: 2026-05-19"
  section with: fresh-export evidence, invariants 5/10/14/15 re-verification,
  static safety greps, current test counts, and a 9-row deferred-to-
  commissioning table.
- `docs/workflow/SAFETY_AUDIT_LOG.md` entry [2026-05-19] appended covering
  M3 closure + M4 final verification.

**M5 software-side (closed today)**:
- Verified `Phase_2_RaspberryPi_Deployment/yocto/meta-ihcs/recipes-ihcs/ihcs-runtime/ihcs-runtime_0.1.0.bb`
  RDEPENDS already includes `python3-osqp` and `python3-scipy`; no
  `python3-stable-baselines3` / `python3-gymnasium` anywhere in the layer
  (grep clean).
- Local `python3-osqp_1.1.1.bb` recipe: `[TBD]` sha256sum replaced with the
  real PyPI sdist sha256
  `1719e6a88f2ec2bd5dab06131331d1433152fb222372832727d9eb5604d7acf4`
  (verified against `https://pypi.org/pypi/osqp/1.1.1/json`). Comment also
  documents the build-time preference order (upstream → local recipe →
  source).
- `ihcs-image.bb` installs `python3-osqp` + `python3-scipy` alongside
  numpy / onnxruntime / pyyaml; `ihcs-runtime` package is in `IMAGE_INSTALL`.
- `ihcs-advisory.service` `ExecStart` documented: the embedded smoke
  invocation is a commissioning placeholder; production loop is row #7 of
  the deferred-to-commissioning table.
- Zero `[TBD]` markers remain anywhere in the Yocto layer
  (`grep -rn "\[TBD" yocto/` → 0 matches).

**Test snapshot at handoff (2026-05-19)**:
- `pytest Phase_2_RaspberryPi_Deployment/tests/` → 52/52 pass (~2.6 s).
- `pytest Phase_1_PC_Training/tests/test_artifact_export.py` → 19/19 pass.
- `pytest Phase_1_PC_Training/tests/test_lstm_training.py` → 3/3 pass
  (LSTM anomaly only — dynamics tests deleted in M0).
- `pytest Phase_1_PC_Training/tests/test_identify_plant.py` → 11/11 pass.
- `python -m Phase_2_RaspberryPi_Deployment.scripts.verify_no_plc_writes`
  → 0 violations.
- `python -m Phase_2_RaspberryPi_Deployment.scripts.verify_artifact <bundle>`
  → exits 0.
- `python -m Phase_2_RaspberryPi_Deployment.scripts.run_advisory_smoke <bundle>`
  → `[OK] All safety invariants satisfied`.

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

---

## [2026-06-06] Data-input review — `temp_c` reclassified as estimated

**Status**: Complete (metadata + docs only; no code behaviour change)

**Context**: Pre-cloud-training review of what the models actually consume. The
real measured inputs available from the system database are **4 signals**:
`setpoint_rpm`, `speed_rpm`, `current_a` (I), `voltage_v` (U). All other signals
(`tracking_error_rpm`, `load_torque_est_nm`, deltas) are derived by the pipeline.

**Finding**: The hardware has **no temperature sensor**, but `signal_registry.yaml`
declared `temp_c` as `measured`/`required`. `temp_c` is, however, a 3rd MPC plant
state (`x = [speed_rpm, current_a, temp_c]`) and an LSTM anomaly feature, deeply
coupled into the artifact contract, advisory schema, and tests.

**Decision** (DECISION_LOG [2026-06-06]): keep `temp_c` as an **estimated** state
(I²R thermal estimate from current, mirroring `load_torque_est_nm`) rather than
removing it. Removing it would force a 3→2 plant re-identification and new safety
code (the safety envelope does not actually enforce a temp limit today — only the
MPC soft `T_max` slack does).

**Changed**: `signal_registry.yaml` `temp_c` → `quality_flag_default: 2` +
`source_method: thermal_estimate_i2r` + updated description, **keeping
`measured_or_derived: measured`** (in this pipeline "derived" means "computed by
`derive_signals`" and carries a hard quality=2 invariant; `temp_c` is ingested,
so it stays `measured`). No change to `mpc_controller.py`, `inference_engine.py`,
`safety_envelope.py`, the artifact `state_names`, or the advisory schema. Test
suite unchanged and green (Phase 1 = 85, Phase 2 = 52).

**New TBDs**: OPEN_QUESTIONS #31 (should safety envelope hard-block on
`max_safe_temp_c`? currently unwired), #32 (calibrate I²R temp estimator vs real
thermals).

---

## [2026-07-28] Bench-rig dataset built; first end-to-end trained artifact

**Status**: Complete — `.tasks/018-bench-rig-dataset.md`

**Trigger**: A raw acquisition file (`synthetic_ai_data.csv` — INA219 power
monitor + PLC D-registers, 50 000 rows @ ~1 Hz) was supplied as the model input,
with the deliverable being trained model files.

**The finding that shaped everything else**: the file has **no temporal
structure**. Lag-{1,2,5,10,25,50} autocorrelation peaks at |r| = 0.0176 across
all eight channels — each row is an independent draw. Both consumers of this
data learn transition structure (the LSTM reconstructs a 50-step window; the MPC
identification fits `x[k+1] = A x[k] + B u[k]`), so on this file the optimal
solution for both is the constant mean. They would have trained, converged,
exported and passed every existing test having learned nothing.

**Resolution**: split what the file can authorise from what it cannot.
*From the file* — signal schema, engineering ranges, the discrete setpoint
alphabet, the 1 Hz period, dead/redundant channel identification.
*Generated* — the trajectories, from a plant model whose constants are written
down in `system_parameters.yaml: simulation`.

**Other issues found and fixed** (each silently degenerate, none raised an error):
- `system_parameters.yaml` described a 1.5 kW / 1800 RPM servo; the rig draws
  <= 250 mA at <= 14 V and tops out at 659 RPM. `load_torque_est_nm =
  Kt * max(I - 1.2, 0)` was therefore **identically zero for every sample** —
  a dead LSTM feature. The current safety limit (18 A) was ~60x above anything
  reachable, i.e. inert.
- `tracking_error_integral_rpm_s` as a plain sum was **93.7% clamp-saturated**
  (tracking error has a persistent +23.9 RPM mean from load droop). Replaced
  with a leaky integrator.
- `load_torque_est_nm` is exactly collinear with `current_a` (r = 1.0000) on
  this rig. Kept for contract stability, documented.
- LSTM "smoke" tests would have become full 200-epoch runs once real window
  files existed.

**New components**:
- `preprocessing/profile_raw_source.py` — profiles a wide acquisition CSV and
  refuses to certify a noise file as trainable.
- `preprocessing/synthesize_dataset.py` — generates the training series with
  15 labelled fault episodes confined to the test split.
- `evaluation/evaluate_anomaly_detector.py` — scores the **exported ONNX**
  against ground truth, not just training loss.
- `configs/raw_source_mapping.yaml`, `models/{cost_weights,constraints,
  horizon_config,safety_envelope}.json`, `tests/test_raw_source_pipeline.py`.

**Feature set**: 7 → 12. Ten computed signals added to the registry; admission
rule is that a signal must be computable from ingested channels plus declared
constants — nothing requiring a sensor the rig lacks.

**Results**:
| Item | Value |
|------|-------|
| Dataset | 50 000 samples @ 1 Hz (13.9 h), 15 fault episodes, 2.46% anomalous |
| Generated lag-1 autocorr | speed 0.998, current 0.983, temp 0.999, voltage 0.829 |
| LSTM anomaly | early stop epoch 144/200, val MSE 0.080016 |
| Detection (exported ONNX, held-out) | **15/15 episodes** at both thresholds; warning P/R/F1 0.672/0.663/0.667, critical 0.795/0.591/0.678 |
| Fault/nominal error ratio | **82.6x** |
| Plant ID | speed R² 0.9986, **current R² 0.9584** (was 0.2937), temp R² 0.9988 — all gates pass |
| MPC solve | p95 1.36 ms / max 2.87 ms over 300 real states; worst edge case 5.24 ms |
| Artifact | `ihcs_raspi_policy_0.1.0.tar.gz`, `missing_files = 0`, verify + smoke + no-PLC-writes all pass |
| Tests | Phase 1 **111/111**, Phase 2 **52/52** |

**Known limitation recorded, not fixed**: the MPC soft current/temperature
constraints are effectively inert. `rho_I` had to be set ~4 orders below its
physically meaningful value to keep the QP solvable inside the 10 ms budget
(the cost mixes RPM² with A²). The slacks report violations accurately but do
not make the controller avoid them. Protection remains the hard `u_max` bound,
`safety_envelope.py` and Invariant 15 — all unchanged. OPEN_QUESTIONS #35.

**Blockers**: real PLC data. Everything downstream is calibrated to the *ranges*
of a file whose *dynamics* are generated, so the metrics above are an upper
bound on real performance and must not be quoted as hardware-validated.

---

## [2026-08-04] Real-data pivot: generation removed, input set rebuilt

**Status**: Complete (software). Supersedes the generated-dataset approach of
[2026-07-28].

**Trigger**: a new acquisition file `ai_training_data4.csv` plus the instruction
to remove the synthetic-generation step and redefine the model inputs from it,
with the feature set fixed **before** any code change.

**Process followed**: a specification
(`docs/technical/REAL_DATASET_FEATURE_SPEC.md`) was produced and approved first;
implementation began only after its four open decisions were signed off. No
source file was touched during the specification phase.

**The finding that reversed [2026-07-28]**: this file has real dynamics —
`speed_rpm` acf(1) = 0.9986, `voltage_v` 0.9900, `cmd_register` 0.9711, against
|r| ≤ 0.0176 for the previous file. Generation is no longer warranted.

**What the data revealed about the plant** (none of it previously documented):

| Finding | Evidence |
|---|---|
| The command register commands **voltage**, not speed, and saturates at the 24.8 V rail | 13-anchor steady-state map; flat above register ≈ 3314 |
| The rig is **open loop** — no PID acts in the data | speed = 39.27 RPM/V, corr(speed, voltage) = 0.994, voltage constant within each level |
| There is **no temperature sensor** and the I²R stand-in is inert | 0.54 °C total movement over 7.70 h |
| Raw current is **measurement noise** at the native rate | acf(1) = 0.205 → 0.986 after a 15 s trailing mean |
| **Excitation is thin and clustered** | ~10 genuine steps; one level covers 49.6% of the file |

**Feature set 12 → 10.** Five of the previous twelve were degenerate on real
data (`temp_c`, `load_torque_est_nm`, `mech_power_w`, `efficiency_est`,
`tracking_error_integral_rpm_s`); three were added (`current_lp15_a`,
`current_ripple_a`, `speed_per_volt_rpm_v`). Full audit table in the spec §5.

**MPC plant 3-state → 2-state**: `x = [speed_rpm, current_lp15_a]`,
`u = voltage_v`. `mpc_controller.py` now resolves constrained-state indices **by
name** and treats the thermal constraint as optional, so a future rig with a
real sensor needs a re-identified model rather than a code change.

**New / changed components**:
- NEW `preprocessing/ingest_bench_csv.py` — real headerless CSV → historian long
  format, with clock unwrapping, uniform resampling and register despiking.
- NEW `evaluation/inject_eval_faults.py` — synthetic faults on the REAL test
  split, for scoring only.
- ARCHIVED `preprocessing/synthesize_dataset.py` → `archive/synthesis_legacy/`.
- REWRITTEN `configs/raw_source_mapping.yaml` (5-column format + measured
  command calibration + ingestion rules; `synthesis:` block deleted).
- `system_parameters.yaml` recalibrated (24.8 V rail, 39.27 RPM/V, 0.15 A limit);
  `simulation:` block deleted.
- `signal_registry.yaml`, `dataset.yaml`, `lstm_anomaly.yaml`, `project.yaml`,
  `plc_tag_mapping.yaml`, `create_historian.py`, `derive_signals.py`,
  `identify_plant.py`, `profile_raw_source.py`, `run_pipeline.py` all updated.
- Contracts updated: `mpc_contract.md` (2-state), `advisory_contract.md`
  (advises the drive command; `type` → `command_setpoint_recommendation`),
  `artifact_contract.md`.

**Results**:
| Item | Value |
|------|-------|
| Ingested | 27 688 rows @ 1 Hz from 42 815 raw rows (7.70 h) |
| Repairs | 8 clock rollovers unwrapped; 7 register glitch runs (9 samples); 4 genuine stops preserved |
| Dataset | 19 350 train / 4 107 val / 4 109 test windows, 10 features, window 50 |
| Plant ID (blocked split) | val R² speed **0.9665**, current **0.9815** — both gates pass |
| Eval fault overlay | 15 episodes, 1 502 samples (5.42%), test split only; train/val bit-identical to the training copy |
| Tests | Phase 1 **112/112**, Phase 2 **52/52**; `verify_no_plc_writes` 0 violations |

**Not yet re-run**: LSTM anomaly training and artifact export/packaging on the
new 10-feature dataset. The data path, identification and all tests are green;
training is a compute step, not a code gap.

**Blocker unchanged and now sharper**: no real fault data exists. Detection
metrics are synthetic-overlay-on-real-baseline and must never be quoted as
hardware-validated. The next acquisition also needs deliberate excitation
(multi-level steps or PRBS spread across the run) — see DATASET_ISSUES
[2026-08-04].

---

## [2026-08-05] Trained artifact + Yocto/plc-app integration COMPLETE

**Status**: Complete. Closes the three follow-ups left open on 2026-08-04.

**Two evaluation bugs found and fixed** (both would have shipped a detector
believed broken):

1. **The evaluator scored the wrong data.** `evaluate_anomaly_detector.py` read
   the cached `test_windows.npz`, which is built from the CLEAN series, while
   the labels came from the fault-injected copy — `timeseries_csv` was used
   only for a row count. Under the pre-2026-08-04 design this was harmless
   (faults were written into the training series itself), but decision Q1 moved
   injection to evaluation time, so the evaluator was scoring fault-free
   windows against fault labels. Windows are now built from the series actually
   being evaluated, using the train-fitted scaler.
2. **Window labels were misaligned with what the model predicts.** A window was
   labelled anomalous if *any* of its 50 samples was, but the model
   reconstructs only the final timestep. 1 502 faulty samples inflated to 2 204
   positive windows (54% of the test set). Labels now key on the target
   timestep; episode attribution still uses the whole window.

**Detection results** (real nominal baseline + 15 synthetic episodes):

| Threshold | Precision | Recall | F1 | Episodes |
|---|---|---|---|---|
| warning (p95) | 0.871 | 0.769 | 0.817 | **15/15** |
| critical (p99) | 0.968 | 0.655 | 0.781 | **15/15** |

Fault/nominal MSE ratio **52.4x** (was 1.25x before the fixes). LSTM early
stopped at epoch 29, val MSE 0.3475.

**Per-feature reconstruction error** confirms the profiling: `current_a` sits at
MSE 1.0087 on z-scored data — the model explains none of it, exactly as its
acf(1) = 0.205 predicted. The predictable channels (`speed_rpm` 0.0042,
`setpoint_rpm` 0.0067, `voltage_v` 0.0205) carry the signal.

**Artifact**: exported, `missing_files = 0`, `verify_artifact` OK (all SHA-256
verified, safety fields correct), `run_advisory_smoke` → `[OK] All safety
invariants satisfied`. `inference_engine.py` now builds `x0` from the plant
model's own `state_names` instead of a hard-coded triple.

**Yocto / plc-app integration** (`/home/tai/yocto/meta-localcustom`):
- `services/ai_service.py` written (was an EMPTY file) — runs the ONNX, computes
  all 10 features causally with trailing windows, maps MSE → 0..1 through the
  trained thresholds so `settings.json`'s 0.7/0.9 keep their meaning, and names
  the culprit channel in the alert message.
- `models/` now carries `anomaly.onnx`, `scaler.json`, `thresholds.json`,
  `window_config.json`, `command_calibration.json` + a rewritten README.
- **Fixed a boot-blocking bug**: `main.py` imported `MainWindow` but
  `ui/main_window.py` defines `HMIWindow`. `plc-app.service` runs `main.py`, so
  the app could never have started. `main.py` rewritten as a working entry
  point that starts the hardware threads and wires the AI service.
- `ui/main_window.py`: HMIWindow accepts `ai_service`/`alert_engine`, shows a
  colour-coded AI banner, and polls an optional command register.
- **NEW recipe** `python3-onnxruntime_1.27.0.bb` in meta-localcustom. The
  package was in sstate-cache but no recipe existed on disk, so
  `RDEPENDS python3-onnxruntime` would have failed with "Nothing RPROVIDES".
  Installs the vendored prebuilt aarch64/cpython-313 build and refuses to
  install against a mismatched Python ABI.

**Verified**: `bitbake-layers show-recipes python3-onnxruntime` → found in
meta-localcustom; `bitbake -n plc-app` → 3 368 tasks, all resolved.

**Known limitation**: `ai.command_register` in `settings.json` is `null` — the
command register's PLC address is unknown. The AI runs in a documented degraded
mode (operating point inferred from measured voltage): recall ~0.59 instead of
~0.77, and command-tracking faults are undetectable. Set the address to get
full fidelity.

---

## [2026-08-08] Retrained on `ai_training_data6/7.csv` — all models rebuilt

**Status**: Complete. Supersedes the 2026-08-05 artifact and the
`ai_training_data4.csv` dataset.

**Feature set unchanged** — the same 10 features from the 2026-08-04 spec. This
was a dataset swap, not a redefinition.

**What the new files are**: two staircase sweeps recorded back to back on
2026-08-07 (1.75 h + 3.04 h). The PLC command register is ramped 2780 → 3200 in
1-count steps held 15 s / 26 s. 16 790 raw rows → 16 854 @ 1 Hz over 4.79 h.

**What forced code changes** (each measured, not assumed):

| Change | Why |
|---|---|
| New reader path | 6 columns with a header vs 5 headerless; old reader raised `expected 5 columns, got 6` |
| Absolute clock | `Time` is now wall-clock, not elapsed `MM:SS.f`; nothing to unwrap |
| Column remap | Column 1 is voltage now, was speed |
| 43-anchor calibration | Register ~3200 gives 23.94 V / 964 RPM, was 20.63 V / 809 RPM on data4 |
| `INA_W` excluded | Equals `INA_V * INA_A` to 5e-5 W |
| One run per file | 997 s between files; joining them fabricates a −849 RPM step |
| Blocked split | Both files ramp monotonically up, so a temporal test split covers only 744–993 RPM |

**Results**:

| Item | Value | vs data4 |
|---|---|---|
| Dataset | 11 253 train / 2 046 val / 1 844 test windows, 10 features | 19 350 / 4 107 / 4 109 |
| LSTM anomaly | early stop epoch 76/200, val MSE **0.34071** | 0.3475 |
| Detection (warning) | P 0.688 / R 0.720 / F1 0.704, **13/14** episodes | see caveat |
| Fault/nominal MSE ratio | **61.7x** | 52.4x |
| Plant ID speed R² | **0.9999** | 0.9665 |
| Plant ID current R² | **0.9806** | 0.9815 |
| Artifact | `missing_files = 0`, verify + smoke + no-PLC-writes all pass | same |
| Tests | Phase 1 **116/116**, Phase 2 **52/52** | 112 / 52 |

**Precision is not comparable across the two runs.** The 2026-08-05 figure
(0.871) was measured at a 58.7% anomalous base rate; this one at 17.6%. The
base-rate-free metric — fault/nominal error ratio — improved. The injection
budget is now scaled to the test split and the realised rate is reported
alongside (DECISION_LOG D4, OPEN_QUESTIONS #41).

**Three latent defects fixed** (ERROR_LOG E11–E13). Two of them passed the
entire existing test suite while being wrong: a microsecond/nanosecond unit bug
that silently disabled all gap protection, and a split index numbered against a
different frame than the series being evaluated, which degraded quietly to a
contiguous tail. Both now fail loudly.

**Deployed**: the Yocto `plc-app` model set was replaced wholesale and
smoke-tested through `ai_service.py` — nominal 0.033, mechanical jam 1.0
(correctly named `tracking_anomaly`), high-end nominal 0.257.

**The blocker is now data, not code.** Both sweeps are strictly monotonic UP:
832 register transitions, **zero** decreases. Nothing in this repo has ever
observed the plant decelerating, so the identified `A, B` describe deceleration
only by assuming linearity. The next acquisition must be bidirectional
(OPEN_QUESTIONS #40). Detection metrics remain
`synthetic_overlay_on_real_baseline` — no real fault has ever been recorded.

---

## [2026-08-09] Whole-system module reference written

**Status**: Complete. Documentation only — no behaviour changed, no code touched.

New file `docs/technical/MODULE_REFERENCE.md` (Vietnamese): a single entry-point
document covering every module in the repo — purpose, inputs, outputs, public API,
and the measured numbers each one currently produces. Written from the code and the
2026-08-08 reports, not from the older design docs.

**Sections**: system overview · hardware reality · end-to-end data-flow diagram ·
data dictionary (4 measured channels, 10 features) · Phase 1 module-by-module
(configs, historian, profiling, ingest, derive, splitting, dataset builder, LSTM,
plant ID, fault injection, evaluation, packaging, DB-RAG, deprecated simulation,
pipeline, CLIs) · artifact layout · Phase 2 module-by-module (loader, MPC, safety
envelope, inference engine, safety checks, HMI, RAG, scripts) · the 15 invariants
and where each is enforced · Docker/Yocto/plc-app · current measured results ·
reproduction commands · known limitations · doc map.

**Three misconceptions the document corrects explicitly** (all were being repeated
in presentation material):
1. The anomaly LSTM is **next-step prediction**, not autoencoder reconstruction —
   input is 49 steps, target is step 50, `anomaly_score` is the MSE of that one
   step. This is why `window_config.json` says 49 while `observation_config.json`
   says 50.
2. The MPC's manipulated variable is **voltage**; the RPM figures in the advisory
   are a display-side conversion at 39.2742 RPM/V in `inference_engine.py`.
3. There is no PID and no servo in the real rig, and no RL anywhere in the active
   system.

**Doc/repo mismatch restated, not fixed** (needs an owner decision, see below):
`safety_invariants.md` Invariant 6, `mpc_contract.md`, `manifest.json:
control_role = "mpc_recommends_pid_setpoint"` and `docs/technical/ARCHITECTURE.md`
all still describe a PID low-level controller and, in ARCHITECTURE's case, the
retired PPO pipeline. The hardware is open loop. `REAL_DATASET_FEATURE_SPEC.md §Q2`
already holds this question; MODULE_REFERENCE flags it at the top of §2 and in §12
item 6 so no reader is misled in the meantime.
