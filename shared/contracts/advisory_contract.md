# advisory_contract.md — IHCS Phase 2 Advisory Output Contract

## Purpose
Defines the required format for advisory JSON output produced by Phase 2.

---

## Required Advisory JSON Schema

```json
{
  "timestamp_utc": "2026-01-01T00:00:00Z",
  "mode": "advisory_only",
  "system_id": "ihcs_servo_conveyor",
  "current_state": {
    "setpoint_rpm": 1500,
    "speed_rpm": 1488,
    "tracking_error_rpm": 12,
    "current_a": 2.4,
    "temp_c": 43.2,
    "voltage_v": 48.1,
    "load_torque_est_nm": 0.7
  },
  "recommendation": {
    "type": "pid_setpoint_recommendation",
    "recommended_delta_setpoint_rpm": -50,
    "recommended_setpoint_rpm": 1450,
    "confidence": 0.82
  },
  "model_evidence": {
    "mpc_controller_version": "0.1.0",
    "mpc_solver_status": "solved",
    "mpc_iterations": 25,
    "mpc_solve_ms": 0.42,
    "mpc_slack_violation_current_a": 0.0,
    "mpc_slack_violation_temp_c": 0.0,
    "lstm_anomaly_score": 0.21,
    "anomaly_threshold": 0.6
  },
  "safety": {
    "safety_envelope": "pass",
    "human_approval_required": true,
    "autonomous_action": false,
    "plc_write_performed": false,
    "plc_write_allowed": false
  },
  "rag_context": {
    "status": "available",
    "sources": []
  },
  "operator_action_required": true
}
```

---

## Required Fields

All of the following must always be present and must not be overridden:

| Field | Required Value | Notes |
|-------|---------------|-------|
| `mode` | `"advisory_only"` | Never any other value in v1 |
| `safety.human_approval_required` | `true` | Never `false` in v1 |
| `safety.autonomous_action` | `false` | Never `true` in v1 |
| `safety.plc_write_allowed` | `false` | Never `true` in v1 |
| `safety.plc_write_performed` | `false` | Never `true` in v1 |
| `operator_action_required` | `true` | Never `false` in v1 |

---

## Safety Envelope States

| `safety.safety_envelope` | Meaning |
|--------------------------|---------|
| `"pass"` | Recommendation within bounds; output is valid |
| `"clipped"` | Recommendation was clipped to safety bounds |
| `"blocked"` | Recommendation was blocked; no setpoint in output |

When `safety_envelope = "blocked"`, `recommendation` may be null or include a block reason.

---

## RAG Context
- `status` can be `"available"`, `"unavailable"`, or `"not_configured"`.
- `sources` is a list of retrieved chunk references.
- If RAG is unavailable, advisory output is still produced (graceful degradation).
- RAG context cannot modify the `safety` block.

---

## MPC model_evidence keys (added 2026-05-17)

| Key | Type | Notes |
|-----|------|-------|
| `mpc_controller_version` | string (semver) | Replaces the deprecated `ppo_policy_version`. Tracks the artifact / MPC config version. |
| `mpc_solver_status` | string | One of `solved`, `solved inaccurate`, `primal infeasible`, `dual infeasible`, `max iter reached`, `time limit reached`, `solver_error`. |
| `mpc_iterations` | int | osqp iteration count for this tick. |
| `mpc_solve_ms` | float | Wall-clock solve time in milliseconds. Should stay < 10 ms on Pi 4. |
| `mpc_slack_violation_current_a` | float ≥ 0 | Slack used on the current upper bound at step 0. 0 means the hard constraint was tight; > 0 means the model predicted a current overshoot that the soft constraint absorbed. |
| `mpc_slack_violation_temp_c` | float ≥ 0 | Slack used on the temperature upper bound at step 0. Same semantics. |

When `mpc_solver_status` is anything other than `solved` / `solved inaccurate`,
the `recommendation` block MUST set `recommended_delta_setpoint_rpm = null`,
`recommended_setpoint_rpm = null`, `confidence = 0.0`, and include a
`block_reason` derived from the solver status (Invariant 15).
