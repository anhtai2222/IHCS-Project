# derived_signal_contract.md — IHCS Derived Signal Contract

## Purpose
Defines rules and formulas for all derived signals computed from measured signals.

---

## General Rules
- Derived signals are stored in `timeseries_samples` with `quality=2`.
- Formula provenance must be stored in `derived_signal_definitions` in SQLite.
- Parameters used in formulas (Kt, no_load_current_a, etc.) must reference `system_parameters.yaml`.
- Do not hardcode system-specific constants.

---

## Derived Signals

### `tracking_error_rpm`
```
tracking_error_rpm = setpoint_rpm - speed_rpm
unit: RPM
quality: 2 (derived)
inputs: setpoint_rpm, speed_rpm
parameters: none
```

### `load_torque_est_nm`
```
load_torque_est_nm = Kt * max(current_a - no_load_current_a, 0)
unit: Nm
quality: 2 (derived)
inputs: current_a
parameters: Kt (from system_parameters.yaml), no_load_current_a (from system_parameters.yaml)
```
Note: This is only used if `load_torque_nm` (measured) is not available or quality < 1.

### `setpoint_delta_rpm`
```
setpoint_delta_rpm = setpoint_rpm[t] - setpoint_rpm[t-1]
unit: RPM
quality: 2 (derived)
inputs: setpoint_rpm (time-shifted)
parameters: none
Note: first sample in run has delta=0 or NaN (configurable)
```

### `speed_delta_rpm`
```
speed_delta_rpm = speed_rpm[t] - speed_rpm[t-1]
unit: RPM
quality: 2 (derived)
inputs: speed_rpm (time-shifted)
parameters: none
Note: first sample in run has delta=0 or NaN (configurable)
```

---

## Torque Estimation Priority
When multiple torque sources are available, use the best available:

| Priority | Signal | Source | Quality |
|----------|--------|--------|---------|
| 1 | `load_torque_nm` | Drive actual torque register | 1 |
| 2 | Torque% × rated_torque_nm | Drive torque percent | 2 |
| 3 | Iq × Kt | Drive Iq current | 2 |
| 4 | `load_torque_est_nm = Kt * max(I - I_no_load, 0)` | Current estimate | 2 |

If priority 1 is used, store as `load_torque_nm` (quality=1).
For all other cases, store as `load_torque_est_nm` (quality=2).

---

## Derivation Report
After each preprocessing run, generate:
```
Phase_1_PC_Training/data/processed/derivation_report.json
```
Fields:
- `run_id`
- `signals_derived` (list with formula and parameter values used)
- `missing_input_signals` (signals that could not be derived due to missing inputs)
- `torque_source_used` (which priority level was used)
