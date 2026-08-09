# ARTIFACT_RELEASE_LOG.md — IHCS Artifact Export and Release Log

_Append-only. Record all artifact exports and releases._

---

## Entry Template
```
### [YYYY-MM-DD] Artifact Name — vX.X.X
- **Path**: artifact folder path.
- **Package**: tar.gz path.
- **Manifest**: key manifest fields.
- **Checksums**: sha256 file path.
- **Models included**: list.
- **Safety mode**: advisory_only | (other for future phases)
- **Notes**: what changed, what's new.
```

---

## Releases

_None yet. Add entries after task 013._

---

## New Entries
_Add below_

### [2026-07-28] `ihcs_raspi_policy` v0.1.0 — first artifact trained on a real feature schema

- **Release**: `Phase_1_PC_Training/artifacts/releases/ihcs_raspi_policy_0.1.0.tar.gz` (766 KB)
- **Bundle**: `Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0/` — 17 files,
  `missing_files = 0`
- **Contents**:
  - `lstm_anomaly/model.onnx` — input `[batch, 49, 12]`, output `[batch, 12]`;
    `thresholds.json` (warning 0.211433 / critical 0.427449), `metrics.json`,
    `window_config.json`
  - `mpc/plant_model.npz` — `(A, B, C, D, dt=1.0, x_eq, u_eq)`, states
    `[speed_rpm, current_a, temp_c]`; `cost_weights.json` (Q=1.0, R=0.5,
    rho_I=1e3, rho_T=1e2), `constraints.json` (u 0..660 RPM, du +/-50 RPM/tick,
    I_max 0.25 A, T_max 70 degC), `horizon_config.json` (N=20, dt=1.0),
    `safety_envelope.json` (delta +/-50 RPM, setpoint 0..660 RPM)
  - `preprocessing/` — `feature_list.json` (**12 features**, was 7),
    `scaler.json`, `observation_config.json`, `signal_registry.json`
    (23 signals), `system_parameters.json` (bench-rig calibrated)
  - `manifest.json`, `model_card.md`, `checksums.sha256`
- **Safety fields**: `safety_mode = advisory_only`, `plc_write_allowed = false`,
  `human_approval_required = true`,
  `control_role = mpc_recommends_pid_setpoint`
- **Verification** (all exit 0):
  - `verify_artifact.py` — all SHA-256 checksums verified, safety fields correct
  - `run_advisory_smoke.py` — `[OK] All safety invariants satisfied`. Notably the
    advisory now **emits a recommendation** rather than blocking: anomaly score
    0.010579 vs warning threshold 0.211433, MPC `solved` in 150 iter / 0.771 ms,
    confidence 0.95, `safety_envelope = "clipped"` (the 660 RPM recommendation
    hits the configured setpoint ceiling — correct behaviour). Previous releases
    always blocked because the smoke observation was at the 1.5 kW-servo scale.
  - `verify_no_plc_writes` — 0 violations
  - `pytest` — Phase 1 111/111, Phase 2 52/52
- **Breaking change vs the previous bundle**: `preprocessing/feature_list.json`
  grew from 7 to 12 entries and the scaler changed accordingly. Phase 2's
  inference engine reads both from the artifact and adapts, so no runtime code
  change is needed — but a Pi holding an older bundle must be updated wholesale;
  mixing an old scaler with this ONNX would silently mis-scale every input.
- **Provenance warning**: trained on generated dynamics (see DATASET_ISSUES and
  RISK_REGISTER [2026-07-28]). **Not commissioning-ready.** Re-run the chain on
  genuine PLC logs and re-export before deploying to controlled hardware.

---

## [2026-08-08] `ihcs_raspi_policy_0.1.0` — rebuilt on `ai_training_data6/7.csv`

- **Source data**: `ai_training_data6.csv` + `ai_training_data7.csv`
  (16 790 raw rows → 16 854 @ 1 Hz, 4.79 h, two historian runs).
- **Contents**: `lstm_anomaly/` (model.onnx, thresholds, metrics,
  window_config) + `mpc/` (plant_model.npz, cost_weights, constraints,
  horizon_config, safety_envelope) + `preprocessing/` (feature_list, scaler,
  observation_config, signal_registry, system_parameters).
- **Verification**:
  - `package_for_raspi` — `missing_files = 0`
  - `verify_artifact` — exit 0, all SHA-256 verified, safety fields correct
    (`advisory_only`, `plc_write_allowed=false`, `human_approval_required=true`)
  - `run_advisory_smoke` — `[OK] All safety invariants satisfied`; MPC
    `solved`, emits a real recommendation (`-50.0` delta → 609.999 RPM,
    envelope `clipped`)
  - `verify_no_plc_writes` — 0 violations
  - `pytest` — Phase 1 116/116, Phase 2 52/52
- **NOT a breaking change vs the 2026-08-05 bundle in shape**: still 10
  features in the same order, still a 49-step ONNX input. **But the weights,
  scaler, thresholds and plant model all changed**, and so did the command
  calibration. The five deployed files are ONE SET — swapping any subset
  silently mis-scales every input.
- **Deployed to** `/home/tai/yocto/meta-localcustom/recipes-app/plc-app/files/models/`:
  anomaly.onnx, scaler.json, thresholds.json, window_config.json, metrics.json,
  feature_list.json, system_parameters.json, and a regenerated
  `command_calibration.json` (**43 anchors**, was 13). Smoke-tested through
  `ai_service.py` at a simulated 1 Hz: nominal 484 RPM → score 0.033 "normal";
  jam (120 RPM at 12.6 V) → score 1.0, correctly named `tracking_anomaly`;
  high-end nominal 955 RPM → 0.257 "normal".
- **Provenance warning**: trajectories are REAL, faults are SYNTHETIC. No real
  fault has been recorded on this rig. Additionally the identification data
  contains **no deceleration at all** (OPEN_QUESTIONS #40). Not
  commissioning-ready.
