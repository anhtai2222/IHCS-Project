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

## Computed Signals added 2026-07-28

Admission rule for anything below: it must be computable from already-ingested
channels plus constants declared in `system_parameters.yaml`. A signal that
would require instrumentation the rig does not have is not eligible.
See DECISION_LOG.md [2026-07-28].

### `power_w`
```
power_w = voltage_v * current_a
unit: W
quality: 2 (derived)
inputs: voltage_v, current_a
parameters: none
```
Note: This is exactly what the INA219 power register (`INA_mW`) reports — that
register is the chip's internal product of the other two channels (measured at
0.26% median relative error over 50 000 rows), not an independent measurement.
It is computed rather than ingested so the model is not fed the same
information twice. See DATASET_ISSUES.md [2026-07-28].

### `mech_power_w`
```
mech_power_w = load_torque_est_nm * speed_rpm * 2*pi/60
unit: W
quality: 2 (derived)
inputs: load_torque_est_nm, speed_rpm
parameters: none
```

### `efficiency_est`
```
efficiency_est = clip(mech_power_w / max(power_w, 1e-6), 0, 1)
unit: ratio
quality: 2 (derived)
inputs: mech_power_w, power_w
parameters: none
```
Note: Clipped because a value above 1 is physically impossible and would only
indicate torque-estimate drift. Collapse toward 0 while `power_w` stays high is
the signature of a stalled or jammed belt.

### `accel_rpm_s`
```
accel_rpm_s = speed_delta_rpm / dt
unit: RPM/s
quality: 2 (derived)
inputs: speed_rpm (time-shifted)
parameters: none — dt is measured from consecutive sample timestamps,
            falling back to derive_signals.default_dt_s
```

### `tracking_error_integral_rpm_s`
```
tracking_error_integral_rpm_s =
    clamp( I[t-1] * exp(-dt / error_integral_tau_s) + tracking_error_rpm * dt )
unit: RPM*s
quality: 2 (derived)
inputs: setpoint_rpm, speed_rpm
parameters: error_integral_tau_s, error_integral_clamp_s (project.yaml),
            rated_speed_rpm (system_parameters.yaml)
clamp: +/- error_integral_clamp_s * rated_speed_rpm
```
Note: The leak is **required**, not cosmetic. Tracking error on a loaded
conveyor has a persistent non-zero mean, so a plain sum drifts to the clamp and
becomes a constant — measured at 93.7% of samples pinned before the leak was
introduced. See DATASET_ISSUES.md [2026-07-28].

### `tracking_error_pct`
```
tracking_error_pct = 100 * tracking_error_rpm / max(|setpoint_rpm|, 1)
unit: percent
quality: 2 (derived)
inputs: setpoint_rpm, speed_rpm
parameters: none
```

### `resistance_est_ohm`
```
resistance_est_ohm = voltage_v / max(current_a, 1e-4)
unit: ohm
quality: 2 (derived)
inputs: voltage_v, current_a
parameters: none
```

### `power_delta_w`
```
power_delta_w = power_w[t] - power_w[t-1]
unit: W
quality: 2 (derived)
inputs: power_w (time-shifted)
parameters: none
Note: first sample in run has delta=0 or NaN (configurable)
```

### `thermal_margin_c`
```
thermal_margin_c = max_safe_temp_c - temp_c
unit: degC
quality: 2 (derived)
inputs: temp_c
parameters: max_safe_temp_c (system_parameters.yaml)
```
Note: **Telemetry/audit only.** This does NOT make the safety envelope enforce a
temperature limit — `max_safe_temp_c` remains unwired in `safety_envelope.py`
(OPEN_QUESTIONS #31).

### `current_margin_a`
```
current_margin_a = max_safe_current_a - current_a
unit: A
quality: 2 (derived)
inputs: current_a
parameters: max_safe_current_a (system_parameters.yaml)
```
Note: Telemetry/audit only; the hard current block lives in `safety_envelope.py`.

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
