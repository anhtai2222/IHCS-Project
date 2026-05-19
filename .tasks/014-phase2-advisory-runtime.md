# 014-phase2-advisory-runtime.md — Phase 2 Advisory Runtime

## Goal
Implement the Raspberry Pi advisory-only runtime.

## Status
PENDING

## Prerequisites
- Task 013 completed (artifact packaged and available).

## Instructions
1. Read `shared/safety/safety_invariants.md` (mandatory before any Phase 2 code).
2. Read `shared/contracts/advisory_contract.md` — output format.
3. Read `shared/contracts/artifact_contract.md` — artifact loading.

4. Implement `Phase_2_RaspberryPi_Deployment/runtime/artifact_loader.py`:
   - Load artifact from directory.
   - Verify SHA256 checksums — fail closed if invalid.
   - Verify `manifest.json` safety fields.
   - Load ONNX models and preprocessing configs.

5. Implement `Phase_2_RaspberryPi_Deployment/runtime/inference_engine.py`:
   - Build observation vector from live input.
   - Normalize using scaler.
   - Run LSTM anomaly inference → anomaly_score, risk_level.
   - Run PPO setpoint inference → recommended_delta_setpoint_rpm.
   - Apply safety envelope (clip/block).
   - Produce advisory JSON (with all required safety fields).

6. Implement `Phase_2_RaspberryPi_Deployment/runtime/safety_envelope.py`:
   - Clips delta setpoint to [min_delta, max_delta].
   - Clips setpoint to [absolute_min, absolute_max].
   - Blocks output if anomaly_score > critical_threshold.
   - Blocks output if current or temperature exceeds limits.

7. Implement optional RAG context (fail gracefully if index missing).

8. Implement `Phase_2_RaspberryPi_Deployment/scripts/run_advisory_smoke.py`.
9. Implement `Phase_2_RaspberryPi_Deployment/scripts/verify_artifact.py`.
10. Implement `Phase_2_RaspberryPi_Deployment/scripts/verify_no_plc_writes.py`.
11. Write tests.

## Output Files
```
Phase_2_RaspberryPi_Deployment/runtime/artifact_loader.py
Phase_2_RaspberryPi_Deployment/runtime/inference_engine.py
Phase_2_RaspberryPi_Deployment/runtime/safety_envelope.py
Phase_2_RaspberryPi_Deployment/runtime/__init__.py
Phase_2_RaspberryPi_Deployment/scripts/run_advisory_smoke.py
Phase_2_RaspberryPi_Deployment/scripts/verify_artifact.py
Phase_2_RaspberryPi_Deployment/scripts/verify_no_plc_writes.py
Phase_2_RaspberryPi_Deployment/tests/test_advisory_runtime.py
```

## Acceptance Criteria
- [ ] Artifact loads with checksum verification.
- [ ] Invalid checksum causes fail-closed (no advisory output).
- [ ] Advisory JSON produced with all required safety fields.
- [ ] `mode=advisory_only` in every output.
- [ ] `human_approval_required=true` in every output.
- [ ] `plc_write_allowed=false` in every output.
- [ ] `plc_write_performed=false` in every output.
- [ ] Safety envelope clips/blocks unsafe recommendations.
- [ ] RAG unavailability degrades gracefully.
- [ ] No PLC write functions implemented anywhere.
- [ ] Tests pass.
