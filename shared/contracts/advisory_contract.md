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
    "voltage_v": 24.79,
    "current_lp15_a": 0.029,
    "speed_per_volt_rpm_v": 39.2
  },
  "recommendation": {
    "type": "command_setpoint_recommendation",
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

## Semantics of the recommendation [2026-08-04]

The MPC advises **the drive command** — on the current bench hardware that is
the PLC command register, which sets motor **voltage/duty**, not a speed
setpoint tracked by a PID.

This wording changed because the acquisition file shows no closed speed loop
operating: terminal voltage is constant within each register level and speed
follows it at 39.27 RPM/V (corr = 0.994). Describing the output as a "PID
setpoint" claimed a controller that is not present in the data.

**Wire-format field names are deliberately unchanged**
(`recommended_delta_setpoint_rpm`, `recommended_setpoint_rpm`). They are the
published schema that Phase 2, the artifact manifest and the safety tests all
key on, and renaming them is a coordinated change with no functional benefit —
the quantity is still "how far to move the command, expressed in the plant units
the operator reads". `type` moved from `pid_setpoint_recommendation` to
`command_setpoint_recommendation` because that string is descriptive rather than
structural. A full rename is tracked in OPEN_QUESTIONS #36.

Two consequences a reader must not miss:

- `tracking_error_rpm` in `model_evidence`/observations is now the deviation
  from the commanded level's **measured steady-state operating point**, not a
  servo error.
- `mpc_slack_violation_temp_c` is **`null`** on hardware without a temperature
  sensor (the present case), not `0`. Zero would assert "no violation" of a
  constraint that does not exist.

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
