# SAFETY_AUDIT_LOG.md — IHCS Safety Audit Log

_Append-only. Record all safety-relevant changes, checks, and verifications._

---

## Entry Template
```
### [YYYY-MM-DD] Audit Title
- **Task/Stage**: Which task triggered this entry.
- **Change or check**: What was changed or verified.
- **Safety invariant**: Which invariant this relates to.
- **Result**: Pass | Fail | Pending
- **Notes**: Details.
```

---

## Advisory-Only Policy (established 2026-05-03)

The following safety invariants are non-negotiable for Phase 2 v1:

1. `mode = advisory_only` in all advisory outputs.
2. `human_approval_required = true` in all advisory outputs.
3. `autonomous_action = false` in all advisory outputs.
4. `plc_write_allowed = false` in all advisory outputs and manifest.
5. `plc_write_performed = false` in all advisory outputs.
6. PPO action space is `recommended_delta_setpoint_rpm` or `recommended_setpoint_rpm` only.
7. PPO must not output PWM, motor voltage, torque command, or PLC register write.
8. RAG cannot override safety gates.
9. RAG cannot approve actions.
10. RAG cannot write PLC.
11. Invalid artifact checksum must fail closed.
12. Missing RAG index must fail gracefully (not block advisory output).
13. Bad input quality must block or degrade advisory safely.
14. Recommendations must be clipped/blocked by safety envelope.

---

## Audit Entries

### [2026-05-03] Initial safety policy established
- **Task/Stage**: Stage 0 — Skeleton setup
- **Change or check**: Safety invariants documented in `shared/safety/safety_invariants.md` and `shared/safety/advisory_only.md`.
- **Safety invariant**: All 14 invariants above.
- **Result**: Pending — no runtime code exists yet.
- **Notes**: Must be re-audited after Phase 2 implementation (task 015).

---

## New Entries

### [2026-05-18] M0–M4 — PPO → Linear MPC migration audit
- **Task/Stage**: `.tasks/017-mpc-controller.md` milestones M0 through M4
- **Change or check**:
  - Invariant 5 reframed in `shared/safety/safety_invariants.md` to be
    controller-agnostic (still mandates `recommended_delta_setpoint_rpm`
    or `recommended_setpoint_rpm` as the only allowed output).
  - **Invariant 15 added**: MPC infeasibility must fail safe; block advisory
    with `block_reason = "mpc_<status>"`, null the recommendation, never
    return a stale or cached previous action.
  - PPO source archived to `archive/ppo_legacy/`; active-tree grep is clean
    (0 stale imports, 0 PLC writes).
  - New `Phase_2_RaspberryPi_Deployment/runtime/mpc_controller.py` solves the
    QP via osqp with warm-start; every non-`solved` status maps to a
    `block_reason`.
  - `inference_engine.py` converted to MPC path; advisory JSON's
    `model_evidence` now includes `mpc_solver_status`, `mpc_iterations`,
    `mpc_solve_ms`, `mpc_slack_violation_current_a`,
    `mpc_slack_violation_temp_c`. All five safety fields are still set
    unconditionally regardless of solver outcome.
  - Artifact format updated: `mpc/` replaces `ppo_setpoint/`; `lstm_dynamics/`
    dropped. Manifest schema and `artifact_contract.md` updated.
  - All Phase 2 test fixtures rebuilt against the new layout. Test counts:
    `test_advisory_runtime.py` 21 passed; `test_mpc_controller.py` 10 passed;
    `test_identify_plant.py` 11 passed.
- **Safety invariant**: 5 (reframed), 10 (unchanged, re-verified), 14
  (re-verified), 15 (new — verified by `test_mpc_returns_block_reason_on_infeasibility`
  and `test_mpc_no_stale_recommendation_when_blocked`).
- **Result**: **Pass** — all relevant grep checks and tests green.
- **Notes**: The PPO inference path is gone from the active tree. The runtime
  still honours every advisory-only contract. M5 (Yocto recipe adjustments) is
  the only remaining migration milestone.

---

### [2026-05-19] M3 closure + M4 final verification (simulator data)
- **Task/Stage**: `.tasks/017-mpc-controller.md` — M3 finish-line + M4 closure.
- **Change or check**:
  - **M3 finish-line**:
    - Stale generated bundle `Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0/` (which still contained `ppo_setpoint/` and `lstm_dynamics/` from a pre-migration export run) **deleted**, along with its companion `releases/ihcs_raspi_policy_0.1.0.tar.gz`. `.gitkeep` restored so the empty directories survive git.
    - `Phase_1_PC_Training/configs/signal_registry.yaml` `model_usage:` entries cleaned. Active consumers now declared per-signal: `lstm_anomaly` (anomaly detection) and `mpc_setpoint` (Linear MPC); `lstm_dynamics`/`ppo_setpoint` removed from every list. A header comment documents the 2026-05-17 archive.
    - **Fresh export executed end-to-end**: `python -m Phase_1_PC_Training.export.package_for_raspi Phase_1_PC_Training/configs/export_raspi.yaml .` → produced new bundle with `mpc/` + `lstm_anomaly/` + `preprocessing/` only. `missing_files = 0`.
    - `python -m Phase_2_RaspberryPi_Deployment.scripts.verify_artifact <bundle>` → exits 0; `safety_mode = advisory_only`, `plc_write_allowed = False`, `human_approval_required = True`, all SHA-256 checksums verified.
    - `python -m Phase_2_RaspberryPi_Deployment.scripts.run_advisory_smoke <bundle>` → `[OK] All safety invariants satisfied`. MPC: `solved`, 50 iter, 0.322 ms. Anomaly score on synthetic input is far above the simulator-data threshold → safety envelope correctly blocks the recommendation (defense in depth working as designed).
  - **M4 code-side closure**:
    - `Phase_2_RaspberryPi_Deployment/tests/test_mpc_feasibility.py` (6 tests) exercises the advisory engine end-to-end through MPC: feasibility emits a recommendation, infeasibility blocks per Invariant 15, blocked advisory never reuses last-good recommendation, consecutive advisories smooth, engine 95th-percentile `mpc_solve_ms < 10 ms`.
    - `python -m Phase_2_RaspberryPi_Deployment.scripts.verify_no_plc_writes` → 0 violations.
    - `docs/technical/SAFETY_VERIFICATION.md` updated with a "Run: 2026-05-19" section that lists the fresh-export evidence, all five safety invariants re-verified, the static greps, the test counts, and a 9-item table of hardware-dependent items explicitly deferred to commissioning (so the next agent / commissioning engineer has a definitive checklist).
- **Safety invariant**: 5 (action space — re-verified statically + dynamically), 10 (fail-closed on tamper / missing checksum — `test_artifact_loader_rejects_tampered_file` + `test_artifact_loader_rejects_missing_checksums` pass), 14 (five safety fields unconditional — 18 advisory tests pass), 15 (MPC infeasibility → block — 4 tests across `test_mpc_controller.py` and `test_mpc_feasibility.py` pass).
- **Result**: **Pass** — software-side safety verification complete on simulator-default data.
- **Notes**:
  - The remaining items in the 9-row "deferred to commissioning" table (real-parameter calibration of `mpc/constraints.json`, plant re-identification on real data, anomaly threshold re-calibration, Pi 4 solve-time profile, Yocto build verification, `journalctl` advisory observability, real-observation smoke run) cannot be closed in a software-only environment. They are explicitly punted to the commissioning sprint and do **not** block thesis-software acceptance.
  - The M5 milestone — Yocto recipe edits (`python3-osqp`, `python3-scipy`; drop SB3/gymnasium) — is completed on the source side in this same session; build verification on `walnascar` joins the commissioning checklist.

---

### [2026-07-28] Safety limits recalibrated to the bench rig + MPC slack limitation recorded

- **Task/Stage**: Bench-rig dataset build (raw acquisition -> trained artifact).
- **Change or check**:
  - **Safety limits changed in `Phase_1_PC_Training/configs/system_parameters.yaml`**:
    - `safety.max_safe_current_a`: **18.0 A -> 0.30 A**
    - `motor.rated_current_a`: 12.0 A -> 0.25 A
    - `motor.no_load_current_a`: 1.2 A -> 0.02 A
    - `motor.Kt`: 0.65 -> 0.1736 Nm/A
    - `motor.rated_speed_rpm`: 1800 -> 660 RPM
    - `motor.rated_torque_nm`: 8.0 -> 0.04 Nm
    - `safety.max_safe_temp_c`: **unchanged at 85.0 degC**
  - **Why this is a safety improvement, not a relaxation**: the previous 18 A
    limit was ~60x above anything this hardware can draw (measured peak 0.25 A),
    so it could never trigger — the current safety check was inert. The new
    limit is 1.2x the measured rated current and can actually fire. The old
    values also made `load_torque_est_nm` identically zero for every sample
    (`Kt * max(I - 1.2, 0)` with I <= 0.25), silently killing one LSTM feature.
    Derivations are recorded inline in the YAML; superseded values are preserved
    in a comment block. See DATASET_ISSUES.md [2026-07-28].
  - **MPC soft-constraint limitation recorded (no code change)**: the QP mixes
    RPM^2 tracking cost with A^2 / degC^2 slack cost. A physically competitive
    `rho_I` (~5e7) drives the Hessian condition number to ~1e8; measured
    behaviour at that setting is osqp `max_iter` at the constraint boundary,
    20-22 ms per solve (over the 10 ms Pi budget) and spurious
    `mpc_solver_error` blocks on benign states. Shipped values
    `rho_I = 1e3 / rho_T = 1e2` were selected by sweep as the largest that keep
    every tested state solving. At this level the slacks **report** violations
    accurately (0.0317 A reported at I = 0.29 A vs `I_max` 0.25; 4.87 degC at
    T = 75 vs `T_max` 70) but are too weak to make the MPC trade tracking away
    to avoid them.
    **This is not a safety regression**: the soft slacks were never the
    protective mechanism. Protection is (a) the hard input bound `u_max = 660`
    RPM, which caps achievable current, (b) `safety_envelope.py`'s hard clip and
    anomaly block, and (c) Invariant 15 fail-safe on solver failure — all three
    unchanged and all still tested. Filed as OPEN_QUESTIONS #35.
  - **New MPC configs** (`Phase_1_PC_Training/models/*.json`) replace the
    exporter's 1.5 kW-scale defaults: `u_max` 3000 -> 660 RPM,
    `du` +/-200 -> +/-50 RPM/tick, `I_max` 10 -> 0.25 A, `T_max` 80 -> 70 degC,
    `dt` 0.1 -> 1.0 s, safety envelope delta +/-200 -> +/-50 RPM and setpoint
    bound 3000 -> 660 RPM.
- **Safety invariant**: 5 (action space — unchanged, still
  `recommended_delta_setpoint_rpm`), 14 (five safety fields unconditional),
  15 (MPC infeasibility -> block).
- **Result**: **Pass** — see the verification block in TASK_HISTORY.md
  [2026-07-28] for the executed commands and outputs.
- **Notes**:
  - `max_safe_temp_c` remains **unwired** in `safety_envelope.py` — unchanged
    from the 2026-06-06 finding, still OPEN_QUESTIONS #31. The new
    `thermal_margin_c` signal is telemetry only and does **not** constitute a
    temperature block.
  - No change to `mpc_controller.py`, `inference_engine.py`,
    `safety_envelope.py`, the artifact `state_names`, or the advisory schema.
  - All new limits are derived from *observed data ranges*, not a motor
    datasheet. Confirm against the nameplate at commissioning
    (OPEN_QUESTIONS #9-#14).

---

## [2026-08-04] Safety review — feature set, plant state, and MPC bound handling

**Scope**: the real-data rebuild (DECISION_LOG [2026-08-04]). Three changes
touch safety-relevant code.

**1. Current safety limit recalibrated — 0.30 A → 0.15 A.**
The previous limit was set from a rig drawing up to 250 mA. This rig's current
distribution is p50 27.5 mA / p99 54.4 mA, so a 0.30 A limit sat roughly 10×
above anything reachable and could never bind — an inert limit. 0.15 A is above
every steady-state sample but below the observed start-up transient, so the
constraint can actually act. **Direction of change: more conservative.**

**2. `max_safe_temp_c` removed.**
The hardware has no temperature sensor. The limit was never enforced by
`safety_envelope.py` (OPEN_QUESTIONS #31, now closed as not-applicable), and the
`temp_c` signal it applied to was an I²R estimate that moves 0.54 °C across a
7.70 h run. Removing an unenforced limit on a non-existent measurement removes a
false assurance; it does not remove a protection. The MPC's thermal slack is
likewise gone — it reported violations of a constraint that could not be
violated. `mpc_slack_violation_temp_c` is now `null` rather than `0.0`, so no
consumer can read "no violation" from a constraint that does not exist.

**3. NEW — MPC output is clamped to its declared bounds.**
osqp satisfies constraints only to its convergence tolerance. On the 2-state
plant this surfaced as a solution of 200.006 against a declared 200.0 rate
limit — small, but an advisory reporting a value outside its own published
envelope is indefensible, and the margin moves with plant conditioning. The
first control move is now clamped to
`[max(u_min, u_prev + du_min), min(u_max, u_prev + du_max)]` in deviation form
before publication. **Direction of change: strictly more conservative.**
`safety_envelope.py` remains the independent backstop (Invariant 15) — unchanged.

**Unchanged and re-verified**
- No PLC writes anywhere: `verify_no_plc_writes` → 0 violations.
- Advisory fields `mode=advisory_only`, `human_approval_required=true`,
  `plc_write_allowed=false` — untouched.
- Block-on-infeasible path (Invariant 15) — untouched, tests green.
- Phase 2 suite 52/52 including all safety and HMI tests.

**Deferred to commissioning**: confirm the 0.15 A limit against the motor
datasheet, and the command-register calibration against the drive's
configuration (OPEN_QUESTIONS #33).
