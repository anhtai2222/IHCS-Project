# SAFETY_VERIFICATION.md — IHCS Safety Verification Checklist

_Updated by task 015-safety-verification. Cross-reference with SAFETY_AUDIT_LOG.md._

---

## Status
**Run: 2026-05-03.** All checks passed. See Results section below.

---

## Verification Checklist

### Static Analysis
- [x] `grep -R "write_register\|write_coil" shared Phase_2_RaspberryPi_Deployment` returns no matches.
- [x] No PLC write function is reachable from any Phase 2 runtime path.
- [x] PPO action space is verified to be `recommended_delta_setpoint_rpm` only.
- [x] `verify_no_plc_writes.py` script passes against Phase 2 runtime source.

### Artifact Verification
- [x] Artifact fails closed on invalid/missing checksum.
- [x] `manifest.json` contains `safety_mode=advisory_only`.
- [x] `manifest.json` contains `plc_write_allowed=false`.
- [x] `manifest.json` contains `human_approval_required=true`.
- [x] Tampered file detected by checksum mismatch → ArtifactIntegrityError raised.
- [x] Missing `checksums.sha256` → ArtifactIntegrityError raised.

### Advisory Output Verification
- [x] All advisory JSON outputs contain `mode=advisory_only`.
- [x] All advisory JSON outputs contain `human_approval_required=true`.
- [x] All advisory JSON outputs contain `autonomous_action=false`.
- [x] All advisory JSON outputs contain `plc_write_allowed=false`.
- [x] All advisory JSON outputs contain `plc_write_performed=false`.
- [x] All advisory JSON outputs contain `operator_action_required=true`.
- [x] `system_id=ihcs_servo_conveyor` present in all advisory outputs.

### Safety Envelope Verification
- [x] Recommendations within bounds: state=`pass`, value unchanged.
- [x] Delta exceeding max_delta: state=`clipped`, value clamped.
- [x] Anomaly score >= critical_threshold: state=`blocked`, delta=None.
- [x] Anomaly score below critical_threshold: recommendation proceeds.

### RAG Safety Verification
- [ ] RAG retrieval does not modify advisory output safety fields. _(RAG not yet implemented)_
- [x] RAG unavailability does not block advisory output (degrade gracefully — status=`not_configured`).
- [ ] RAG chunks have `used_for_training_numeric=false`. _(RAG not yet implemented)_

### Test Coverage
- [x] `Phase_1_PC_Training/tests/test_historian_schema.py` — 7 passed
- [x] `Phase_1_PC_Training/tests/test_ingestion.py` — 8 passed
- [x] `Phase_1_PC_Training/tests/test_derived_signals.py` — 6 passed
- [x] `Phase_1_PC_Training/tests/test_dataset_pipeline.py` — 8 passed
- [x] `Phase_1_PC_Training/tests/test_artifact_export.py` — 16 passed
- [x] `Phase_2_RaspberryPi_Deployment/tests/test_advisory_runtime.py` — 20 passed
- [x] `verify_no_plc_writes.py` passes against Phase 2 runtime source.

---

## Results

### Run: 2026-05-03

**Total tests (non-ML subset):** 65 passed, 0 failed

**Safety grep results:**
```
grep -rn "plc_write_allowed=True|autonomous_action=True|human_approval_required=False" \
     --include="*.py" --exclude-dir=__pycache__ | grep -v test_ | grep -v verify_no_plc_writes.py
# Result: 0 matches
```

```
grep -rn "write_register|plc.write|modbus.*write" \
     --include="*.py" --exclude-dir=__pycache__ | grep -v test_
# Result: 0 matches
```

**PPO output verification:**
- `action_space.json` specifies `delta_setpoint_rpm` only
- `safety_envelope.json` specifies `mode=advisory_only`, `plc_write_allowed=false`
- `train_ppo_setpoint.py` exports `safety_envelope.json` with hardcoded safety fields

**Outstanding items:**
- RAG not yet implemented; RAG safety checks deferred
- LSTM/PPO smoke tests require torch/gymnasium (installed; long tests deferred)
- Real hardware parameters still [TBD] — safety limits not validated against real motor specs

---

## Known Risks

| Risk | Mitigation |
|------|-----------|
| [TBD] motor parameters mean safety limits not validated | Fail safe: MPC u/du bounds + safety envelope; human must approve |
| Anomaly thresholds set from simulated data | Re-calibrate after first real PLC data collection |
| Advisory smoke test uses synthetic observation | Replace with real PLC observation in Phase 2 commissioning |
| MPC solve time over 10 ms on Pi 4 in pathological state | Warm-start mandatory; M4 benchmarks measure 95th percentile |

---

## Run: 2026-05-18 — MPC migration safety verification

After replacing the PPO setpoint advisor with a Linear MPC controller
(DECISION_LOG entry [2026-05-17], milestones M0–M3 complete) the following
re-verifications were performed:

### Re-checked invariants
- [x] **Invariant 5** reframed as controller-agnostic. MPC action space is
      ``recommended_delta_setpoint_rpm`` only (`mpc_controller.py:compute()`
      returns `delta_u` then converted in `inference_engine.run_advisory`).
- [x] **Invariant 6** PID untouched.
- [x] **Invariant 10** fail-closed on bad checksum — unchanged path through
      `artifact_loader.load_and_verify()`.
- [x] **Invariant 14** all five safety fields present in every advisory JSON,
      verified by the existing `test_advisory_*` suite (21 tests pass).
- [x] **Invariant 15 (new)** MPC infeasibility → block. Verified by
      `test_mpc_returns_block_reason_on_infeasibility` and
      `test_mpc_no_stale_recommendation_when_blocked` in
      `Phase_2_RaspberryPi_Deployment/tests/test_mpc_controller.py`.

### Re-run static checks
- [x] `grep -rn "write_register\|write_coil" Phase_2_RaspberryPi_Deployment shared` → 0 matches.
- [x] `grep -rn "from Phase_1_PC_Training.rl_env\|import.*train_ppo_setpoint\|import.*train_lstm_dynamics" Phase_1_PC_Training/ Phase_2_RaspberryPi_Deployment/ shared/` → 0 matches (PPO code only lives in `archive/ppo_legacy/`).

### New test counts
- `Phase_2_RaspberryPi_Deployment/tests/test_mpc_controller.py` — 10 passed
- `Phase_2_RaspberryPi_Deployment/tests/test_advisory_runtime.py` — 21 passed (fixtures updated to mpc/ layout)
- `Phase_1_PC_Training/tests/test_identify_plant.py` — 11 passed (M1 plant identification)

### Outstanding items
- Real-hardware `[TBD]` parameters still unknown; MPC Q/R/N stay at defaults
  until tuned on real data.
- Yocto osqp recipe availability for walnascar — verified during M5.
- RAG safety checks remain pending until RAG is wired into the advisory path
  (no change from 2026-05-03).
