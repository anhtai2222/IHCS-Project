# 007-derived-signals.md — Derived Signal Computation

## Goal
Implement computation and storage of derived features in SQLite.

## Status
PENDING

## Prerequisites
- Task 006 completed (raw ingestion works).

## Instructions
1. Read `shared/contracts/derived_signal_contract.md`.
2. Implement `Phase_1_PC_Training/preprocessing/derive_signals.py`:
   - Compute `tracking_error_rpm = setpoint_rpm - speed_rpm`.
   - Compute `load_torque_est_nm = Kt * max(current_a - no_load_current_a, 0)`.
   - Implement torque priority logic (drive actual → torque% → Iq → current estimate).
   - Compute `setpoint_delta_rpm` and `speed_delta_rpm`.
   - Insert derived signals into `timeseries_samples` with `quality=2`.
   - Store formula provenance in `derived_signal_definitions`.
   - Generate `Phase_1_PC_Training/data/processed/derivation_report.json`.
3. Write tests.

## Output Files
```
Phase_1_PC_Training/preprocessing/derive_signals.py
Phase_1_PC_Training/tests/test_derived_signals.py
Phase_1_PC_Training/data/processed/derivation_report.json  (generated, gitignored)
```

## Command to Test
```bash
python -m Phase_1_PC_Training.preprocessing.derive_signals \
  --db Phase_1_PC_Training/data/historian/ihcs.sqlite \
  --config Phase_1_PC_Training/configs/project.yaml
```

## Acceptance Criteria
- [ ] Derived signals stored in `timeseries_samples` with `quality=2`.
- [ ] Formula provenance stored in `derived_signal_definitions`.
- [ ] Kt and no_load_current_a read from `system_parameters.yaml`, not hardcoded.
- [ ] Torque priority logic implemented.
- [ ] Derivation report generated.
- [ ] Tests pass.
