# dataset_acquisition_contract.md — IHCS Dataset Acquisition Contract

## Purpose
Defines canonical signals, their acquisition methods, sources, and derived formulas.

---

## Canonical Signals

| Signal | Unit | Measured/Derived | Required | Description |
|--------|------|-----------------|----------|-------------|
| `setpoint_rpm` | RPM | Measured | Yes | PID speed reference / command setpoint |
| `speed_rpm` | RPM | Measured | Yes | Actual motor/conveyor speed from encoder |
| `current_a` | A | Measured | Yes | Drive output current |
| `temp_c` | °C | Measured | Yes | Motor or drive temperature |
| `voltage_v` | V | Measured | Yes | DC bus or supply voltage |
| `load_torque_nm` | Nm | Measured | No | Drive actual torque output (if available) |
| `load_torque_est_nm` | Nm | Derived | Yes | Estimated torque from current |
| `tracking_error_rpm` | RPM | Derived | Yes | `setpoint_rpm - speed_rpm` |
| `setpoint_delta_rpm` | RPM | Derived | Yes | `setpoint_rpm[t] - setpoint_rpm[t-1]` |
| `speed_delta_rpm` | RPM | Derived | Yes | `speed_rpm[t] - speed_rpm[t-1]` |
| `pid_output_percent` | % | Measured | No | PID controller output percentage |
| `operation_mode` | int | Measured | No | Drive/system operation mode code |
| `alarm_code` | int | Measured | No | Drive/system alarm code |

---

## Signal Sources

### `setpoint_rpm`
- Primary: speed reference / command register `[TBD: register address]`
- Fallback: HMI setpoint log / PID internal setpoint

### `speed_rpm`
- Primary: encoder feedback / actual speed register `[TBD: register address]`
- Fallback: drive speed estimate

### `current_a`
- Primary: drive output current `[TBD: register address]`
- Fallback: phase current / DC current estimate

### `temp_c`
- Primary: motor temperature sensor `[TBD: register address]`
- Fallback: drive temperature / thermal estimate

### `voltage_v`
- Primary: DC bus voltage / supply voltage `[TBD: register address]`
- Fallback: none

### `load_torque_nm`
- Primary: drive actual torque output register (if available) `[TBD]`
- Fallback: torque percent × rated torque

### `pid_output_percent`
- Primary: PID output register `[TBD: register address]`
- Fallback: not available (signal becomes optional)

---

## Derived Signal Formulas

### `tracking_error_rpm`
```
tracking_error_rpm = setpoint_rpm - speed_rpm
quality = 2
```

### `load_torque_est_nm`
```
load_torque_est_nm = Kt * max(current_a - no_load_current_a, 0)
quality = 2
```
Where `Kt` and `no_load_current_a` come from `system_parameters.yaml`.

### Torque Estimation Priority
1. Use `load_torque_nm` (drive actual torque) if available and quality=1.
2. Use torque percent × rated torque if available.
3. Use Iq current × Kt if available.
4. Use `Kt * max(current_a - no_load_current_a, 0)`.

### `setpoint_delta_rpm`
```
setpoint_delta_rpm = setpoint_rpm[t] - setpoint_rpm[t-1]
quality = 2
```

### `speed_delta_rpm`
```
speed_delta_rpm = speed_rpm[t] - speed_rpm[t-1]
quality = 2
```

---

## Required System Parameters (in `system_parameters.yaml`)
| Parameter | Unit | Default | Description |
|-----------|------|---------|-------------|
| `Kt` | Nm/A | `[TBD]` | Motor torque constant |
| `no_load_current_a` | A | `[TBD]` | No-load current |
| `rated_current_a` | A | `[TBD]` | Rated motor current |
| `rated_torque_nm` | Nm | `[TBD]` | Rated motor torque |
| `max_safe_current_a` | A | `[TBD]` | Safety envelope: max allowed current |
| `max_safe_temp_c` | °C | `[TBD]` | Safety envelope: max allowed temperature |
| `gear_ratio` | - | `[TBD]` | Gear ratio (if applicable) |

All parameters must be configurable. Do not hardcode.
