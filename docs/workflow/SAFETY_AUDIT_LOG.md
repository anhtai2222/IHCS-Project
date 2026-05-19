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
