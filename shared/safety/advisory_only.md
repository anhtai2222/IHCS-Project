# advisory_only.md — IHCS Phase 2 Advisory-Only Policy

## Policy Statement
IHCS Phase 2 v1 is advisory-only. The system produces recommendations for human operators. No autonomous actuation. No PLC writes.

## Mandatory Advisory Output Fields
Every advisory output produced by Phase 2 must include:

```json
{
  "mode": "advisory_only",
  "safety": {
    "human_approval_required": true,
    "autonomous_action": false,
    "plc_write_allowed": false,
    "plc_write_performed": false
  }
}
```

These fields must never be omitted, set to false/null, or overridden by any component including RAG.

## Operator Workflow
1. Phase 2 produces advisory JSON.
2. Operator reviews the recommendation.
3. Operator decides whether to apply it.
4. Operator manually adjusts the PLC setpoint (if approved).
5. Phase 2 does not take any automated action.

## What Phase 3 May Add (not v1)
- Real PLC write path (after safety validation and explicit approval).
- Closed-loop control mode.

Any code implementing a real PLC write path must not be added to v1.
