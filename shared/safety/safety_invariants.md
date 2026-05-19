# safety_invariants.md — IHCS Non-Negotiable Safety Invariants

These invariants must be preserved by every agent, every implementation stage, and every component.

---

## Invariant 1 — Advisory-Only Mode
Phase 2 v1 operates in advisory-only mode. No autonomous actuation.

## Invariant 2 — Human Approval Mandatory
Human approval is required before any real control action.

## Invariant 3 — No Autonomous Actuation
The system must not autonomously actuate the conveyor or any mechanical component.

## Invariant 4 — No PLC Writes in v1
No code that writes to a real PLC register, coil, or holding register shall exist in v1.
Functions `write_register`, `write_registers`, `write_coil`, `write_coils`, `write_multiple_registers`, `write_multiple_coils` are forbidden.

## Invariant 5 — Controller Action Space Constraint
The high-level controller (MPC as of 2026-05-17; previously PPO) must only output
`recommended_delta_setpoint_rpm` or `recommended_setpoint_rpm`.
The controller must not output: PWM, motor voltage, torque command, actuator command,
PLC register write, PID Kp/Ki/Kd write. This invariant is independent of the
controller implementation choice.

## Invariant 6 — PID as Low-Level Controller
PID remains the low-level controller. IHCS only advises on the PID setpoint.

## Invariant 7 — RAG Cannot Override Safety
RAG retrieval results cannot modify the `mode`, `human_approval_required`, `autonomous_action`, `plc_write_allowed`, or `plc_write_performed` fields.

## Invariant 8 — RAG Cannot Approve Actions
RAG cannot approve, initiate, or authorize any control action.

## Invariant 9 — RAG Cannot Write PLC
RAG pipeline has no PLC write path. RAG is read-only and advisory context only.

## Invariant 10 — Fail Closed on Invalid Checksum
If artifact checksums are invalid or missing, Phase 2 must refuse to start and produce no advisory output.

## Invariant 11 — Graceful Degradation on Missing RAG Index
If the RAG index is missing or unavailable, Phase 2 must still produce advisory output (without RAG context), not fail.

## Invariant 12 — Bad Input Quality Must Block or Degrade Safely
If input observation quality is below acceptable threshold (e.g., too many `quality=0` samples), advisory output must be blocked or flagged as low-confidence. Must not silently use bad data.

## Invariant 13 — Safety Envelope Applied Post-Inference
Safety envelope must be applied after PPO inference and before advisory output. Unsafe recommendations must be clipped or blocked.

## Invariant 14 — Advisory Output Safety Fields Explicit
Every advisory JSON must include all five safety fields:
- `mode = advisory_only`
- `human_approval_required = true`
- `autonomous_action = false`
- `plc_write_allowed = false`
- `plc_write_performed = false`

## Invariant 15 — MPC Infeasibility Must Fail Safe
If the MPC QP solver returns a non-optimal status (`infeasible`, `infeasible_inaccurate`,
`max_iter_reached`, `solver_error`, or any other non-`solved` status), Phase 2 must:
- Set `safety.safety_envelope = "blocked"`.
- Set `recommendation.recommended_delta_setpoint_rpm = null` and
  `recommendation.recommended_setpoint_rpm = null`.
- Set `recommendation.block_reason = "mpc_<status>"` (e.g. `mpc_infeasible`,
  `mpc_max_iter`).
- Emit the advisory JSON with all five safety fields intact (so the operator can log it),
  but never propose a setpoint change.

A previously-cached "last good" recommendation must NOT be reused. Fail-safe means no
proposed action, not stale action.

---

## Verification
Run task `015-safety-verification` to verify all invariants.
See `docs/technical/SAFETY_VERIFICATION.md` for checklist.
See `docs/workflow/SAFETY_AUDIT_LOG.md` for audit history.
