"""Create and initialize the IHCS SQLite historian database."""

import argparse
import json
import sqlite3
from pathlib import Path

import yaml


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    created_at_utc TEXT NOT NULL,
    source_file TEXT,
    description TEXT,
    status TEXT DEFAULT 'active'
);

CREATE TABLE IF NOT EXISTS signals (
    signal_id INTEGER PRIMARY KEY AUTOINCREMENT,
    canonical_name TEXT UNIQUE NOT NULL,
    unit TEXT,
    description TEXT,
    measured_or_derived TEXT CHECK(measured_or_derived IN ('measured', 'derived')) NOT NULL,
    required INTEGER DEFAULT 1,
    model_usage TEXT
);

CREATE TABLE IF NOT EXISTS signal_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    signal_id INTEGER REFERENCES signals(signal_id),
    plc_tag TEXT,
    acquisition_method TEXT,
    scale REAL DEFAULT 1.0,
    offset REAL DEFAULT 0.0,
    priority INTEGER DEFAULT 1,
    fallback_source TEXT
);

CREATE TABLE IF NOT EXISTS system_parameters (
    param_key TEXT PRIMARY KEY,
    param_value TEXT,
    unit TEXT,
    description TEXT,
    updated_at_utc TEXT
);

CREATE TABLE IF NOT EXISTS derived_signal_definitions (
    signal_id INTEGER PRIMARY KEY REFERENCES signals(signal_id),
    formula TEXT NOT NULL,
    input_signals TEXT,
    parameters_used TEXT,
    description TEXT
);

CREATE TABLE IF NOT EXISTS timeseries_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT REFERENCES runs(run_id),
    signal_id INTEGER REFERENCES signals(signal_id),
    timestamp_utc TEXT NOT NULL,
    value REAL,
    quality INTEGER DEFAULT 1,
    source_method TEXT
);

CREATE INDEX IF NOT EXISTS idx_ts_run_signal
    ON timeseries_samples(run_id, signal_id, timestamp_utc);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT REFERENCES runs(run_id),
    timestamp_utc TEXT NOT NULL,
    event_type TEXT,
    alarm_code INTEGER,
    description TEXT
);

CREATE TABLE IF NOT EXISTS labels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT REFERENCES runs(run_id),
    time_start_utc TEXT NOT NULL,
    time_end_utc TEXT NOT NULL,
    label_type TEXT,
    label_value TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS preprocessing_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT REFERENCES runs(run_id),
    created_at_utc TEXT,
    config_snapshot TEXT,
    status TEXT
);

CREATE TABLE IF NOT EXISTS dataset_exports (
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

CREATE TABLE IF NOT EXISTS artifact_registry (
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

CREATE TABLE IF NOT EXISTS ingestion_errors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT REFERENCES runs(run_id),
    row_number INTEGER,
    raw_row TEXT,
    error_type TEXT,
    error_message TEXT,
    timestamp_utc TEXT DEFAULT (datetime('now'))
);
"""


def create_historian(db_path: str, signal_registry_path: str | None = None,
                     system_parameters_path: str | None = None) -> None:
    """Create and initialize the IHCS SQLite historian."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")

        if signal_registry_path:
            _seed_signals(conn, signal_registry_path)

        if system_parameters_path:
            _seed_system_parameters(conn, system_parameters_path)

        conn.commit()

    print(f"Historian created: {db_path}")


def _seed_signals(conn: sqlite3.Connection, registry_path: str) -> None:
    with open(registry_path) as f:
        registry = yaml.safe_load(f)

    derived_defs = {
        "tracking_error_rpm": {
            "formula": "setpoint_rpm - speed_rpm",
            "input_signals": json.dumps(["setpoint_rpm", "speed_rpm"]),
            "parameters_used": json.dumps({}),
            "description": "Difference between setpoint and actual speed",
        },
        "speed_delta_rpm": {
            "formula": "speed_rpm[t] - speed_rpm[t-1]",
            "input_signals": json.dumps(["speed_rpm"]),
            "parameters_used": json.dumps({}),
            "description": "First difference of speed_rpm",
        },
        # [2026-07-28] Computed features — see DECISION_LOG.md [2026-07-28].
        # [2026-08-04] load_torque_est_nm, mech_power_w, efficiency_est,
        # tracking_error_integral_rpm_s, tracking_error_pct, resistance_est_ohm,
        # power_delta_w and thermal_margin_c removed: each was measurably
        # degenerate on the real acquisition file. See
        # docs/technical/REAL_DATASET_FEATURE_SPEC.md §5.
        "power_w": {
            "formula": "voltage_v * current_a",
            "input_signals": json.dumps(["voltage_v", "current_a"]),
            "parameters_used": json.dumps({}),
            "description": "Electrical input power (equals the INA219 power register)",
        },
        "accel_rpm_s": {
            "formula": "speed_delta_rpm / dt",
            "input_signals": json.dumps(["speed_rpm"]),
            "parameters_used": json.dumps({}),
            "description": "Angular acceleration from consecutive speed samples",
        },
        "current_lp15_a": {
            "formula": "trailing_mean(current_a, current_filter_window_s)",
            "input_signals": json.dumps(["current_a"]),
            "parameters_used": json.dumps(["current_filter_window_s"]),
            "description": (
                "15 s trailing mean of current_a — the load-carrying component. "
                "Raw current is acf(1)=0.205 on this rig, i.e. mostly noise."
            ),
        },
        "current_ripple_a": {
            "formula": "trailing_std(current_a, current_filter_window_s)",
            "input_signals": json.dumps(["current_a"]),
            "parameters_used": json.dumps(["current_filter_window_s"]),
            "description": (
                "15 s trailing standard deviation of current_a — separates "
                "noisy current from high current."
            ),
        },
        "speed_per_volt_rpm_v": {
            "formula": "speed_rpm / voltage_v  (0 when voltage_v <= 1)",
            "input_signals": json.dumps(["speed_rpm", "voltage_v"]),
            "parameters_used": json.dumps({}),
            "description": (
                "Mechanical-health ratio. Median 39.27 rpm/V on this rig and "
                "|r| <= 0.17 against every other feature."
            ),
        },
        "current_margin_a": {
            "formula": "max_safe_current_a - current_a",
            "input_signals": json.dumps(["current_a"]),
            "parameters_used": json.dumps(["max_safe_current_a"]),
            "description": "Headroom to the configured current limit (telemetry only)",
        },
    }

    for sig in registry.get("signals", []):
        conn.execute(
            """INSERT OR IGNORE INTO signals
               (canonical_name, unit, description, measured_or_derived, required, model_usage)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                sig["canonical_name"],
                sig.get("unit"),
                sig.get("description"),
                sig["measured_or_derived"],
                1 if sig.get("required", False) else 0,
                json.dumps(sig.get("model_usage", [])),
            ),
        )

        if sig["canonical_name"] in derived_defs:
            row = conn.execute(
                "SELECT signal_id FROM signals WHERE canonical_name=?",
                (sig["canonical_name"],),
            ).fetchone()
            if row:
                d = derived_defs[sig["canonical_name"]]
                conn.execute(
                    """INSERT OR IGNORE INTO derived_signal_definitions
                       (signal_id, formula, input_signals, parameters_used, description)
                       VALUES (?, ?, ?, ?, ?)""",
                    (row[0], d["formula"], d["input_signals"],
                     d["parameters_used"], d["description"]),
                )


def _seed_system_parameters(conn: sqlite3.Connection, params_path: str) -> None:
    with open(params_path) as f:
        params = yaml.safe_load(f)

    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()

    flat: dict[str, tuple[str, str, str]] = {}

    motor = params.get("motor", {})
    flat["Kt"] = (str(motor.get("Kt", "[TBD]")), "Nm/A", "Motor torque constant")
    flat["no_load_current_a"] = (str(motor.get("no_load_current_a", "[TBD]")), "A", "No-load current")
    flat["rated_current_a"] = (str(motor.get("rated_current_a", "[TBD]")), "A", "Rated current")
    flat["rated_torque_nm"] = (str(motor.get("rated_torque_nm", "[TBD]")), "Nm", "Rated torque")
    flat["rated_speed_rpm"] = (str(motor.get("rated_speed_rpm", "[TBD]")), "rpm", "Rated speed")
    flat["gear_ratio"] = (str(motor.get("gear_ratio", 1.0)), "", "Gear ratio")

    safety = params.get("safety", {})
    flat["max_safe_current_a"] = (str(safety.get("max_safe_current_a", "[TBD]")), "A", "Safety max current")
    flat["max_safe_temp_c"] = (str(safety.get("max_safe_temp_c", "[TBD]")), "degC", "Safety max temperature")

    for key, (val, unit, desc) in flat.items():
        conn.execute(
            """INSERT OR REPLACE INTO system_parameters
               (param_key, param_value, unit, description, updated_at_utc)
               VALUES (?, ?, ?, ?, ?)""",
            (key, val, unit, desc, now),
        )


def get_signal_id(conn: sqlite3.Connection, canonical_name: str) -> int | None:
    row = conn.execute(
        "SELECT signal_id FROM signals WHERE canonical_name=?", (canonical_name,)
    ).fetchone()
    return row[0] if row else None


def main() -> None:
    parser = argparse.ArgumentParser(description="Create IHCS SQLite historian")
    parser.add_argument("--db", required=True, help="Path to SQLite DB file")
    parser.add_argument("--signal-registry",
                        default="Phase_1_PC_Training/configs/signal_registry.yaml")
    parser.add_argument("--system-parameters",
                        default="Phase_1_PC_Training/configs/system_parameters.yaml")
    args = parser.parse_args()

    create_historian(
        db_path=args.db,
        signal_registry_path=args.signal_registry,
        system_parameters_path=args.system_parameters,
    )


if __name__ == "__main__":
    main()
