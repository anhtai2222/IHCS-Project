# 017-mpc-controller.md — Linear MPC Controller (replaces PPO)

## Goal
Replace the PPO-based setpoint advisor with a Linear Model Predictive Controller (MPC)
solved via osqp, while keeping LSTM anomaly detection unchanged. Migration is broken
into six milestones (M0–M5).

## Status
M0 COMPLETE (2026-05-17). M1 COMPLETE (2026-05-18). M2–M5 PENDING.

## Prerequisites
- Read `CLAUDE.md`, `docs/workflow/PROJECT_STATE.md`, `docs/workflow/DECISION_LOG.md`
  (entry [2026-05-17] is the source of truth for this pivot).
- Read `shared/contracts/mpc_contract.md` (new contract — mathematical formulation,
  artifact layout, solver settings).
- Read `shared/safety/safety_invariants.md` — Invariant 5 (controller action space)
  and Invariant 15 (MPC infeasibility fail-safe) are mandatory.
- Read `shared/contracts/advisory_contract.md` for the unchanged advisory JSON
  schema (only `model_evidence.*` keys change).

---

## Milestone Breakdown

### M0 — Workflow docs + archive PPO (no Python code)
1. `docs/workflow/DECISION_LOG.md` entry recorded.
2. `docs/workflow/PROJECT_STATE.md` updated with deprecation + milestone table.
3. `shared/safety/safety_invariants.md` Invariant 5 reframed; Invariant 15 added.
4. `shared/contracts/mpc_contract.md` created.
5. This task file (`.tasks/017-mpc-controller.md`) created.
6. `docs/workflow/OPEN_QUESTIONS.md` extended with MPC TBDs (Q, R, N, u_max, du_max).
7. `docs/workflow/RISK_REGISTER.md` extended with MPC-specific risks.
8. `docs/workflow/AGENT_HANDOFF.md` new entry written.
9. `TODO.md` updated with M0–M5 stages.
10. Archive PPO code:
    ```
    archive/ppo_legacy/
    ├── README.md                                 # explains why archived, date, replacement
    ├── Phase_1_PC_Training/
    │   ├── rl_env/                               # moved from Phase_1_PC_Training/rl_env/
    │   ├── training/
    │   │   ├── train_ppo_setpoint.py
    │   │   └── train_lstm_dynamics.py
    │   └── configs/ppo_setpoint.yaml             # if present
    └── docs/PPO_RATIONALE_AT_TIME_OF_ARCHIVE.md  # 1-pager: what PPO did + why we left
    ```
    After move, also remove PPO-related entries from `train_all_gpu.py` orchestration
    (leave the file in place but strip PPO call — note in DECISION_LOG/M0 if needed).

### M1 — System identification → plant_model.npz
Files to create:
```
Phase_1_PC_Training/identification/__init__.py
Phase_1_PC_Training/identification/identify_plant.py
Phase_1_PC_Training/identification/prbs_input.py        # generates PRBS excitation
Phase_1_PC_Training/tests/test_identify_plant.py
Phase_1_PC_Training/models/plant_model_ss.npz           # output artifact (gitignored)
Phase_1_PC_Training/reports/plant_id_report.md          # R^2, RMSE, pole-zero plot summary
```
Steps:
1. Generate PRBS input via `prbs_input.py` and run `Phase_1_PC_Training/simulation/servo_conveyor_sim.py` to produce excitation data (no real PLC required).
2. In `identify_plant.py`, fit a discrete LTI state-space `(A, B, C, D)` via subspace
   identification (N4SID) or least-squares on the regression form. Use `numpy.linalg.lstsq` if SIPPY unavailable.
3. Validate on a held-out trajectory: report R² for each state, RMSE on `speed_rpm`.
4. Save `(A, B, C, D, dt)` to `plant_model_ss.npz`.
5. Test must check: shapes are (3,3), (3,1), (1,3), (1,1); R² > 0.9 on the synthetic
   validation set.

Acceptance:
- [x] `plant_model_ss.npz` produced, shape-correct (A=(3,3), B=(3,1), C=(1,3), D=(1,1), x_eq=(3,), u_eq=(1,)).
- [x] R² ≥ 0.9 on validation (synthetic). Speed R²_val = 1.0000.
- [x] `plant_id_report.md` populated with metrics + plant time constants (τ ≈ 0.17, 0.25, 87.7 s).
- [x] Test passes on CPU (no GPU needed). 11/11 tests in `test_identify_plant.py` pass.

### M2 — MPC controller code
Files to create / modify:
```
Phase_2_RaspberryPi_Deployment/runtime/mpc_controller.py   # NEW
Phase_2_RaspberryPi_Deployment/runtime/inference_engine.py # MODIFY: swap PPO → MPC block
Phase_2_RaspberryPi_Deployment/tests/test_mpc_controller.py # NEW
Phase_2_RaspberryPi_Deployment/tests/test_advisory_runtime.py # MODIFY: fixtures use mpc/
```
`MPCController` API (suggested):
```python
class MPCController:
    def __init__(self, plant_npz_path: str, cost_json_path: str,
                 constraints_json_path: str, horizon_json_path: str) -> None: ...
    def warm_start(self) -> None: ...
    def compute(self, x0: np.ndarray, r: float, u_prev: float) -> dict:
        """Returns {'delta_u', 'u_next', 'status', 'iterations', 'solve_ms',
                    'slack_violation_current_a', 'slack_violation_temp_c'}."""
```
Solver: osqp. Build the QP problem matrices once (sparsity pattern + bound vectors)
in `__init__`, then update RHS only inside `compute()` to hit <10 ms per tick.

`inference_engine.py` modifications:
- Replace `_run_ppo()` and PPO ONNX session with `MPCController` instance.
- On `status != "solved"`: set `safety_envelope = "blocked"`, populate `block_reason`,
  null out recommendation (Invariant 15).
- Update `model_evidence` keys per `mpc_contract.md`.

Acceptance:
- [ ] `MPCController.compute()` returns `status="solved"` for in-bound `x0`.
- [ ] Returns `status="primal_infeasible"` when constraints made infeasible by `x0`.
- [ ] Solve time on dev machine < 5 ms per tick (smoke).
- [ ] All existing advisory tests pass after fixtures updated.

### M3 — Artifact format update
Files to modify:
```
Phase_1_PC_Training/export/package_for_raspi.py   # build mpc/ instead of ppo_setpoint/
Phase_2_RaspberryPi_Deployment/runtime/artifact_loader.py  # verify mpc/* files
shared/contracts/artifact_contract.md             # MODIFY directory tree + manifest schema
shared/contracts/advisory_contract.md             # MODIFY model_evidence keys
```
- Remove `lstm_dynamics/` from the artifact (no longer used at deployment).
- Replace `ppo_setpoint/` with `mpc/` (4 files per `mpc_contract.md`).
- Update `manifest.json` schema: `models.mpc_setpoint` replaces `models.ppo_setpoint`,
  `models.lstm_dynamics` removed, `control_role: "mpc_recommends_pid_setpoint"`.

Acceptance:
- [ ] `package_for_raspi.py` produces a valid tarball with the new layout.
- [ ] `artifact_loader.load_and_verify()` accepts the new layout and rejects the old.
- [ ] `verify_artifact.py` script works against the new bundle.

### M4 — Tests + safety verification
Files to modify / create:
```
Phase_2_RaspberryPi_Deployment/tests/test_mpc_feasibility.py        # NEW
Phase_2_RaspberryPi_Deployment/tests/test_advisory_runtime.py       # MODIFY
Phase_2_RaspberryPi_Deployment/scripts/verify_no_plc_writes.py      # re-run; no change
docs/technical/SAFETY_VERIFICATION.md                               # MODIFY
docs/workflow/SAFETY_AUDIT_LOG.md                                   # APPEND entry
```
New tests must cover:
- Feasible state → `solved`, recommendation emitted.
- Constraint-violating state → `primal_infeasible`, advisory blocked, no recommendation.
- Warm-start improves solve time across consecutive calls.
- Slack penalties keep solutions inside soft bounds in typical cases.
- Smoothness: consecutive `u_next` values differ by ≤ `du_max`.

Acceptance:
- [ ] All Phase 2 tests pass.
- [ ] `verify_no_plc_writes.py` still returns 0.
- [ ] Safety audit log entry recorded.

### M5 — Yocto recipe adjustments
Files to modify:
```
Phase_2_RaspberryPi_Deployment/yocto/meta-ihcs/recipes-ihcs/ihcs-runtime/ihcs-runtime_0.1.0.bb
Phase_2_RaspberryPi_Deployment/yocto/conf/local.conf.sample          # if new opts needed
Phase_2_RaspberryPi_Deployment/yocto/README.md                       # update deps list
.tasks/018-yocto-build-raspi4.md                                     # may renumber
```
- RDEPENDS add: `python3-osqp`, `python3-scipy`.
- RDEPENDS keep: `python3-numpy`, `python3-pyyaml`, `python3-onnxruntime`.
- RDEPENDS remove (if listed): `python3-stable-baselines3`,
  `python3-gymnasium`.
- Verify on `walnascar`: `meta-openembedded/meta-python` recipe availability for
  `python3-osqp`. If absent, write `recipes-python/osqp/python3-osqp_*.bb`
  pointing at the upstream wheel for aarch64.

Acceptance:
- [ ] `bitbake ihcs-image` succeeds.
- [ ] `python3 -c "import osqp, scipy"` on the booted Pi succeeds.
- [ ] `python3 -m Phase_2_RaspberryPi_Deployment.scripts.verify_no_plc_writes`
      returns 0.
- [ ] `journalctl -u ihcs-advisory` shows advisory JSON with
      `model_evidence.mpc_solver_status = "solved"`.

---

## Output Files (top-level summary)
```
docs/workflow/{DECISION_LOG,PROJECT_STATE,OPEN_QUESTIONS,RISK_REGISTER,AGENT_HANDOFF}.md
shared/safety/safety_invariants.md
shared/contracts/mpc_contract.md                            (new)
shared/contracts/advisory_contract.md                       (modified, M3)
shared/contracts/artifact_contract.md                       (modified, M3)
Phase_1_PC_Training/identification/identify_plant.py        (new, M1)
Phase_1_PC_Training/identification/prbs_input.py            (new, M1)
Phase_1_PC_Training/tests/test_identify_plant.py            (new, M1)
Phase_1_PC_Training/export/package_for_raspi.py             (modified, M3)
Phase_2_RaspberryPi_Deployment/runtime/mpc_controller.py    (new, M2)
Phase_2_RaspberryPi_Deployment/runtime/inference_engine.py  (modified, M2)
Phase_2_RaspberryPi_Deployment/runtime/artifact_loader.py   (modified, M3)
Phase_2_RaspberryPi_Deployment/tests/test_mpc_controller.py (new, M2)
Phase_2_RaspberryPi_Deployment/tests/test_mpc_feasibility.py (new, M4)
Phase_2_RaspberryPi_Deployment/yocto/meta-ihcs/recipes-ihcs/ihcs-runtime/ihcs-runtime_0.1.0.bb (modified, M5)
archive/ppo_legacy/                                         (new, M0)
```

---

## Overall Acceptance Criteria (gate before declaring task done)
- [ ] Every advisory JSON has all five safety fields and `mode = advisory_only`.
- [ ] MPC `primal_infeasible` reliably blocks output (Invariant 15).
- [ ] No PLC write functions exist anywhere (grep check).
- [ ] LSTM anomaly path is unchanged and still works.
- [ ] No PPO code in the active import graph.
- [ ] Yocto image boots and runs the advisory loop successfully.
- [ ] Plant identification report (R² ≥ 0.9 on synthetic data) committed to
      `Phase_1_PC_Training/reports/plant_id_report.md`.
- [ ] All workflow docs updated (CLAUDE.md mandatory post-task list).
