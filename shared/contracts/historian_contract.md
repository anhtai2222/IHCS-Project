# historian_contract.md — IHCS SQLite Historian Contract

## Purpose
Defines the required SQLite schema for the IHCS historian.

---

## Database Path
```
Phase_1_PC_Training/data/historian/ihcs.sqlite
```

---

## Required Tables

### `runs`
Tracks ingestion runs.
```sql
CREATE TABLE runs (
    run_id TEXT PRIMARY KEY,
    created_at_utc TEXT NOT NULL,
    source_file TEXT,
    description TEXT,
    status TEXT DEFAULT 'active'
);
```

### `signals`
Canonical signal registry.
```sql
CREATE TABLE signals (
    signal_id INTEGER PRIMARY KEY AUTOINCREMENT,
    canonical_name TEXT UNIQUE NOT NULL,
    unit TEXT,
    description TEXT,
    measured_or_derived TEXT CHECK(measured_or_derived IN ('measured', 'derived')) NOT NULL,
    required INTEGER DEFAULT 1,
    model_usage TEXT
);
```

### `signal_sources`
Source mappings for signals.
```sql
CREATE TABLE signal_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    signal_id INTEGER REFERENCES signals(signal_id),
    plc_tag TEXT,
    acquisition_method TEXT,
    scale REAL DEFAULT 1.0,
    offset REAL DEFAULT 0.0,
    priority INTEGER DEFAULT 1,
    fallback_source TEXT
);
```

### `system_parameters`
Configurable system constants.
```sql
CREATE TABLE system_parameters (
    param_key TEXT PRIMARY KEY,
    param_value REAL,
    unit TEXT,
    description TEXT,
    updated_at_utc TEXT
);
```

### `derived_signal_definitions`
Formula provenance for derived signals.
```sql
CREATE TABLE derived_signal_definitions (
    signal_id INTEGER REFERENCES signals(signal_id),
    formula TEXT NOT NULL,
    input_signals TEXT,
    parameters_used TEXT,
    description TEXT,
    PRIMARY KEY (signal_id)
);
```

### `timeseries_samples`
Core time-series data (both measured and derived).
```sql
CREATE TABLE timeseries_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT REFERENCES runs(run_id),
    signal_id INTEGER REFERENCES signals(signal_id),
    timestamp_utc TEXT NOT NULL,
    value REAL,
    quality INTEGER DEFAULT 1,
    source_method TEXT
);
CREATE INDEX idx_ts_run_signal ON timeseries_samples(run_id, signal_id, timestamp_utc);
```

### `events`
System events and alarms.
```sql
CREATE TABLE events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT REFERENCES runs(run_id),
    timestamp_utc TEXT NOT NULL,
    event_type TEXT,
    alarm_code INTEGER,
    description TEXT
);
```

### `labels`
Labeled segments for supervised learning.
```sql
CREATE TABLE labels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT REFERENCES runs(run_id),
    time_start_utc TEXT NOT NULL,
    time_end_utc TEXT NOT NULL,
    label_type TEXT,
    label_value TEXT,
    notes TEXT
);
```

### `preprocessing_runs`
Tracks preprocessing pipeline runs.
```sql
CREATE TABLE preprocessing_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT REFERENCES runs(run_id),
    created_at_utc TEXT,
    config_snapshot TEXT,
    status TEXT
);
```

### `dataset_exports`
Tracks ML dataset exports.
```sql
CREATE TABLE dataset_exports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    export_id TEXT UNIQUE,
    created_at_utc TEXT,
    preprocessing_run_id INTEGER REFERENCES preprocessing_runs(id),
    output_path TEXT,
    feature_list TEXT,
    split_config TEXT,
    window_config TEXT,
    scaler_path TEXT,
    status TEXT
);
```

### `artifact_registry`
Tracks exported Raspberry Pi artifacts.
```sql
CREATE TABLE artifact_registry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    artifact_name TEXT,
    artifact_version TEXT,
    created_at_utc TEXT,
    export_id TEXT REFERENCES dataset_exports(export_id),
    artifact_path TEXT,
    tar_gz_path TEXT,
    manifest_json TEXT,
    status TEXT
);
```

### `ingestion_errors`
Logs CSV rows that failed ingestion.
```sql
CREATE TABLE ingestion_errors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT REFERENCES runs(run_id),
    row_number INTEGER,
    raw_row TEXT,
    error_type TEXT,
    error_message TEXT,
    timestamp_utc TEXT DEFAULT (datetime('now'))
);
```

---

## Rules
- SQLite is the canonical historian. Raw CSV is not canonical.
- Measured and derived signals may both be stored in `timeseries_samples`.
- Derived signals must be marked in `signals.measured_or_derived = 'derived'` and have an entry in `derived_signal_definitions`.
- `load_torque_nm` = measured/direct torque (quality=1 when available).
- `load_torque_est_nm` = estimated torque (quality=2).
- Rows with `quality=0` from ingestion are logged to `ingestion_errors`, not stored in `timeseries_samples`.
