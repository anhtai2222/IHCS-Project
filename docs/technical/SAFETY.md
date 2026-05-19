# SAFETY.md — IHCS Safety Design

---

## Safety Model

IHCS Phase 2 v1 is advisory-only. The system:
- Recommends PID setpoint adjustments.
- Does not actuate the conveyor directly.
- Requires human approval before any real control action.
- Does not write to PLC registers in v1.

---

## Non-Negotiable Safety Rules

1. Phase 2 v1 is advisory-only.
2. Human approval is mandatory before any real control action.
3. No autonomous actuation.
4. No real PLC writes in v1.
5. PPO only recommends `recommended_delta_setpoint_rpm` or `recommended_setpoint_rpm`.
6. PID remains the low-level controller.
7. PPO must not output: PWM, motor voltage command, torque command, PLC register write, PID Kp/Ki/Kd write.
8. RAG cannot override safety gates.
9. RAG cannot approve actions.
10. RAG cannot write PLC.
11. Invalid artifact checksum must fail closed (refuse to run).
12. Missing RAG index must fail gracefully (advisory output still produced without RAG).
13. Bad input quality must block or degrade advisory safely (not silently use bad data).
14. Recommendations must be clipped/blocked by safety envelope before output.
15. Every advisory JSON must explicitly include:
    - `mode = advisory_only`
    - `human_approval_required = true`
    - `autonomous_action = false`
    - `plc_write_allowed = false`
    - `plc_write_performed = false`

---

## Safety Envelope
The safety envelope applies post-inference, pre-output:
- Clips `recommended_delta_setpoint_rpm` to `[min_delta, max_delta]`.
- Clips `recommended_setpoint_rpm` to `[absolute_min_setpoint, absolute_max_setpoint]`.
- Blocks output entirely if anomaly score exceeds critical threshold.
- Blocks output if motor current or temperature exceeds configured limits.

Safety envelope parameters are in `ppo_setpoint/safety_envelope.json` inside the artifact.

---

## What Belongs in Future Phase 3 (NOT v1)
- Real PLC write path.
- Closed-loop autonomous control.
- Any form of direct actuator command.

---

## Verification
See `docs/technical/SAFETY_VERIFICATION.md` for verification checklist.
See `docs/workflow/SAFETY_AUDIT_LOG.md` for audit history.

Safety grep command:
```bash
grep -R "write_register\|write_registers\|write_coil\|write_coils\|write_multiple_registers\|write_multiple_coils" \
  shared Phase_2_RaspberryPi_Deployment || true
```
Expected result for v1: no matches.
