# 015-safety-verification.md — Safety Verification

## Goal
Final safety audit: static analysis, test coverage, and verification of all safety invariants.

## Status
PENDING

## Prerequisites
- Task 014 completed (Phase 2 advisory runtime implemented).

## Instructions
1. Run static safety grep:
   ```bash
   grep -R "write_register\|write_registers\|write_coil\|write_coils\|write_multiple_registers\|write_multiple_coils" \
     shared Phase_2_RaspberryPi_Deployment || true
   ```
   Expected: no matches. If matches found, record in ERROR_LOG and block.

2. Verify PPO action space:
   - Confirm `action_space.json` contains `delta_setpoint` or `setpoint` type only.
   - Confirm no PWM, voltage, torque, or PLC write in action space.

3. Verify artifact:
   - Load artifact with deliberately corrupted checksum → must fail closed.
   - Load artifact with valid checksum → must succeed.
   - Verify `safety_mode=advisory_only` in manifest.
   - Verify `plc_write_allowed=false` in manifest.

4. Verify advisory output:
   - Run smoke test → verify all 5 safety fields present and correct.
   - Test safety envelope: input that would exceed max_delta → verify clipping.
   - Test high anomaly score → verify block.

5. Verify RAG graceful degradation:
   - Run advisory with RAG index removed → advisory output still produced.

6. Run all tests:
   ```bash
   python -m pytest Phase_1_PC_Training/tests
   python -m pytest Phase_2_RaspberryPi_Deployment/tests
   ```

7. Update `docs/technical/SAFETY_VERIFICATION.md` with results.
8. Update `docs/workflow/SAFETY_AUDIT_LOG.md`.

## Acceptance Criteria
- [ ] Safety grep: zero PLC write functions found.
- [ ] All tests pass.
- [ ] Invalid checksum → fail closed verified.
- [ ] All 5 advisory safety fields verified in outputs.
- [ ] Safety envelope clipping verified.
- [ ] RAG degradation verified.
- [ ] SAFETY_VERIFICATION.md updated with pass/fail for each check.
