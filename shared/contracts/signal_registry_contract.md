# signal_registry_contract.md — IHCS Signal Registry Contract

## Purpose
Defines the schema and required fields for the signal registry, which maps canonical signal names to their properties.

---

## Signal Registry Schema
Each entry in the signal registry must include:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `canonical_name` | string | Yes | Unique canonical signal name (e.g. `speed_rpm`) |
| `unit` | string | Yes | Engineering unit (e.g. `rpm`, `A`, `°C`) |
| `description` | string | Yes | Human-readable description |
| `acquisition_method` | string | Yes | How signal is acquired |
| `source_priority` | list[string] | Yes | Ordered list of source options |
| `plc_tag` | string | No | PLC/drive tag name (or `[TBD]`) |
| `scale` | float | No | Scale factor (default: 1.0) |
| `offset` | float | No | Offset (default: 0.0) |
| `required` | bool | Yes | Whether signal is required for training |
| `measured_or_derived` | string | Yes | `measured` or `derived` |
| `quality_flag_default` | int | Yes | Default quality flag (1=measured, 2=derived) |
| `model_usage` | list[string] | Yes | Which models use this signal |
| `fallback_source` | string | No | Fallback if primary unavailable |

---

## Example Entry
```yaml
- canonical_name: speed_rpm
  unit: rpm
  description: Actual motor/conveyor speed from encoder feedback
  acquisition_method: encoder_feedback
  source_priority:
    - encoder_feedback
    - drive_speed_estimate
  plc_tag: "[TBD]"
  scale: 1.0
  offset: 0.0
  required: true
  measured_or_derived: measured
  quality_flag_default: 1
  model_usage:
    - lstm_dynamics
    - lstm_anomaly
    - ppo_setpoint
  fallback_source: drive_speed_estimate
```

---

## Storage
The signal registry is stored in:
- `Phase_1_PC_Training/configs/signal_registry.yaml` (source of truth during training)
- `Phase_1_PC_Training/data/processed/signal_registry_snapshot.json` (snapshot per dataset export)
- `Phase_1_PC_Training/artifacts/.../preprocessing/signal_registry.json` (in artifact)
