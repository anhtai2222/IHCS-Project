# raw_plc_csv_contract.md — Raw PLC CSV Input Contract

## Purpose
Defines the required and recommended format for raw PLC/simulation log CSV files used as input to Phase 1.

---

## Minimum Required Format
```csv
timestamp,tag,value
```

## Recommended Format
```csv
timestamp,tag,value,quality,source_method
```

## Column Definitions

| Column | Type | Required | Description |
|--------|------|----------|-------------|
| `timestamp` | ISO 8601 UTC string | Yes | e.g. `2026-01-01T00:00:00.000Z` |
| `tag` | string | Yes | PLC tag name (mapped via `plc_tag_mapping.yaml`) |
| `value` | float | Yes | Signal value in engineering units |
| `quality` | int | No | 1=measured_good, 2=derived_or_estimated, 3=filled_or_interpolated, 0=invalid_or_bad |
| `source_method` | string | No | Source method description (e.g. `encoder_feedback`) |

## Quality Values
| Code | Meaning |
|------|---------|
| 0 | invalid_or_bad — must be logged to `ingestion_errors`, not stored as valid data |
| 1 | measured_good — direct measurement |
| 2 | derived_or_estimated — computed or estimated |
| 3 | filled_or_interpolated — gap-filled |

## Example
```csv
timestamp,tag,value,quality,source_method
2026-01-01T00:00:00.000Z,setpoint_rpm,1500,1,speed_reference_register
2026-01-01T00:00:00.000Z,speed_rpm,1488,1,encoder_feedback
2026-01-01T00:00:00.000Z,current_a,2.4,1,drive_current
2026-01-01T00:00:00.000Z,temp_c,43.2,1,motor_temp_sensor
2026-01-01T00:00:00.000Z,voltage_v,48.1,1,bus_voltage
```

## Rules
- Raw CSV is input transport only. SQLite is canonical.
- If `quality` column is missing, default to `quality=1` for ingestion (flag assumption in ERROR_LOG).
- If `source_method` column is missing, store as null.
- Rows with `quality=0` must be logged to `ingestion_errors` table, not stored in `timeseries_samples`.
- Unknown tags (not in `plc_tag_mapping.yaml`) must be logged to `ingestion_errors` table.
- Timestamps must be parseable as UTC ISO 8601.
