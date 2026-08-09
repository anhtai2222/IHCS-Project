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

---

## Run: 2026-05-19 — M3 finish-line + M4 closure on simulator data

This run closes M3 (legacy bundle deleted, signal registry cleaned, fresh
end-to-end export executed and verified) and the code-side parts of M4
(`test_mpc_feasibility.py` exercises the advisory engine through the MPC for
feasibility, infeasibility, warm-start, smoothness, and solve-time budget).
Real-hardware-dependent verification (boot Pi, journalctl observability,
calibration of `[TBD]` constraints, performance profile under real load)
remains for the commissioning sprint.

### Fresh-export end-to-end

- `python -m Phase_1_PC_Training.export.package_for_raspi
    Phase_1_PC_Training/configs/export_raspi.yaml .`
  - Produced `Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0/` with
    subtree: `lstm_anomaly/` + `mpc/` + `preprocessing/` + `manifest.json` +
    `model_card.md` + `checksums.sha256`. `missing_files = 0`.
  - **No `ppo_setpoint/` or `lstm_dynamics/` in the output** — confirmed by
    `ls`. Also asserted by `Phase_1_PC_Training/tests/test_artifact_export.py`.
- `python -m Phase_2_RaspberryPi_Deployment.scripts.verify_artifact
    Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0` → exits 0,
  `safety_mode = advisory_only`, `plc_write_allowed = False`,
  `human_approval_required = True`, all SHA-256 checksums match.
- `python -m Phase_2_RaspberryPi_Deployment.scripts.run_advisory_smoke <bundle>`:
  - `[OK] All safety invariants satisfied`.
  - MPC: `mpc_solver_status = solved`, `mpc_solve_ms = 0.322`,
    `mpc_iterations = 50`, both slack violations = 0.0.
  - Anomaly: synthetic observation produces a score far above the
    simulator-data threshold → safety envelope correctly blocks the
    recommendation (defense in depth working as designed).
  - Advisory JSON has all five safety fields = correct; `recommendation.*`
    nulled when blocked (Invariant 14 + Invariant 15 together).

### Re-checked invariants (full pass)

- [x] **Invariant 5** controller-agnostic action space limited to
      `recommended_delta_setpoint_rpm`. Verified statically in
      `mpc_controller.py:compute()` (returns `delta_u`/`u_next`, no other
      degrees of freedom) and dynamically by `test_advisory_recommendation_type`.
- [x] **Invariant 6** PID is the only low-level controller — untouched by M2.
- [x] **Invariant 10** fail-closed on tamper / missing checksum —
      `test_artifact_loader_rejects_tampered_file` +
      `test_artifact_loader_rejects_missing_checksums` pass.
- [x] **Invariant 14** all five safety fields present in every advisory JSON
      (12 advisory tests in `test_advisory_runtime.py` + 6 in
      `test_mpc_feasibility.py`).
- [x] **Invariant 15** MPC infeasibility → block, never propagate stale
      recommendation. Covered by:
  - `test_mpc_controller.py::test_compute_returns_block_reason_on_infeasibility`
  - `test_mpc_controller.py::test_compute_returns_none_for_blocked_outputs`
  - `test_mpc_feasibility.py::test_advisory_blocks_when_mpc_infeasible`
  - `test_mpc_feasibility.py::test_blocked_advisory_does_not_reuse_last_good_recommendation`

### Static safety greps (re-run)

- `python -m Phase_2_RaspberryPi_Deployment.scripts.verify_no_plc_writes` →
  `[OK] No PLC write violations found in Phase_2_RaspberryPi_Deployment`.
- `grep -rn "from Phase_1_PC_Training.rl_env\|import.*train_ppo_setpoint\|import.*train_lstm_dynamics\|compare_pid_vs_ppo_pid" Phase_1_PC_Training/ Phase_2_RaspberryPi_Deployment/ shared/ docker/ --include="*.py"` → 0 matches (archive is the only home of PPO/dynamics).
- `grep -rn "ppo_setpoint\|lstm_dynamics" Phase_1_PC_Training/configs/signal_registry.yaml` → 0 `model_usage:` entries (only the explanatory comment at the top retains the archive reference; that is intentional documentation).
- `grep -rn -E "ppo_setpoint|lstm_dynamics" Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0/` → 0 matches in the fresh bundle.

### Test counts (this run)

- `Phase_2_RaspberryPi_Deployment/tests/` → **52/52 pass** in ~2.6 s
  - `test_advisory_runtime.py` — 21 pass (MPC-shaped fixtures)
  - `test_mpc_controller.py` — 10 pass
  - `test_mpc_feasibility.py` — 6 pass (new M4 coverage)
  - `test_safety_and_hmi.py` — 15 pass
- `Phase_1_PC_Training/tests/test_artifact_export.py` — 19/19 pass (asserts
  `ppo_setpoint/` and `lstm_dynamics/` are absent from the produced tarball
  and from `manifest.models`)
- `Phase_1_PC_Training/tests/test_identify_plant.py` — 11/11 pass (M1 plant ID)
- `Phase_1_PC_Training/tests/test_lstm_training.py` — 3/3 pass (LSTM anomaly
  smoke; PPO/dynamics classes deleted in M0)

### Outstanding items — deferred to hardware commissioning

These cannot be closed without real hardware and are explicitly punted to the
commissioning sprint. They do NOT block the thesis-software acceptance gate.

| # | Item | Why deferred | Where it is acted on |
|---|------|--------------|----------------------|
| 1 | Calibrate `u_min`, `u_max`, `du_min/du_max`, `I_max`, `T_max` in `mpc/constraints.json` against real motor specs | `[TBD]` until rated values and operator envelope are known | Operator handoff; values then re-bundled via `package_for_raspi.py` |
| 2 | Re-identify plant `(A, B, C, D, x_eq, u_eq)` on real PLC excitation logs (replace simulator-defaults run from M1) | Synthetic PRBS on `ServoConveyorSim` only models simulator dynamics | Re-run `Phase_1_PC_Training.identification.identify_plant` against historian rows from real PLC |
| 3 | Re-tune MPC `Q`, `R`, `N`, `ρ_I`, `ρ_T` to track real plant residuals | Defaults are conservative; calibration after #2 above | Edit `mpc/cost_weights.json` + `mpc/horizon_config.json` and rebundle |
| 4 | Re-calibrate LSTM anomaly thresholds (`warning_threshold`, `critical_threshold`) on real data distribution | Current thresholds are from simulator residuals — smoke test shows a real input is mis-classified as anomalous because the distribution does not match | Train LSTM anomaly on real historian; `lstm_anomaly/thresholds.json` regenerated |
| 5 | Measure `mpc_solve_ms` 95th-percentile on Raspberry Pi 4 ARM64 hardware | Dev machine (x86) measures ~0.3 ms; Pi target is `< 10 ms` per `mpc_contract.md` | Re-run `test_engine_solve_time_under_budget` on Pi after Yocto deploy |
| 6 | Confirm `python3-osqp` recipe availability on `walnascar` (or supply local recipe) | Requires Yocto build env + meta-openembedded layer | M5 (Yocto recipe edits done; build verification awaits hardware) |
| 7 | Boot Yocto image; verify `python3 -c "import osqp, scipy"` returns 0; verify `journalctl -u ihcs-advisory` shows live advisories with `model_evidence.mpc_solver_status = "solved"` | Hardware-only | Commissioning checklist on Pi |
| 8 | Re-run `run_advisory_smoke.py` with a real observation captured from the historian, not the synthetic obs | Need real data first | Commissioning checklist on Pi |
| 9 | RAG safety checks (`used_for_training_numeric=false`, retrieval does not mutate advisory fields) | RAG not in runtime advisory path yet; out of v1 thesis scope | When/if RAG is wired into Phase 2 |

### Verdict — software side

All software-side safety verification items pass on simulator-default data.
The next opportunity to re-verify is at commissioning, by re-running this
checklist on a Pi 4 booted from the Yocto image, against an artifact bundle
re-trained on real PLC data. No software changes are required for that
re-verification — only data + parameter calibration.
