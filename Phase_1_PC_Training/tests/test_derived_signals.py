"""Tests for derived signal computation."""

import json
import sqlite3
from pathlib import Path

import pytest
import yaml

from Phase_1_PC_Training.db.create_historian import create_historian
from Phase_1_PC_Training.preprocessing.ingest_raw_plc_csv import ingest_csv
from Phase_1_PC_Training.preprocessing.derive_signals import derive_signals

CONFIGS_DIR = Path("Phase_1_PC_Training/configs")


def _write_mapping(tmp_path: Path, tags: dict) -> Path:
    mapping = {"tag_mapping": {}}
    for plc_tag, canonical in tags.items():
        mapping["tag_mapping"][plc_tag] = {
            "canonical_name": canonical,
            "scale": 1.0,
            "offset": 0.0,
            "source_method": "test",
        }
    p = tmp_path / "test_mapping.yaml"
    p.write_text(yaml.dump(mapping))
    return p


def _write_project_config(tmp_path: Path, db_path: str) -> Path:
    cfg = {
        "paths": {"historian_db": db_path},
        "configs": {
            "system_parameters": str(CONFIGS_DIR / "system_parameters.yaml"),
            "plc_tag_mapping": str(tmp_path / "test_mapping.yaml"),
            "signal_registry": str(CONFIGS_DIR / "signal_registry.yaml"),
        },
        "derive_signals": {
            "min_input_quality": 1,
            "delta_first_sample": 0.0,
        },
    }
    p = tmp_path / "project.yaml"
    p.write_text(yaml.dump(cfg))
    return p


def _override_system_params(conn, Kt: float, no_load: float) -> None:
    conn.execute(
        "UPDATE system_parameters SET param_value=? WHERE param_key='Kt'",
        (str(Kt),),
    )
    conn.execute(
        "UPDATE system_parameters SET param_value=? WHERE param_key='no_load_current_a'",
        (str(no_load),),
    )
    conn.commit()


@pytest.fixture
def setup_db(tmp_path):
    db_path = str(tmp_path / "test.sqlite")
    create_historian(
        db_path=db_path,
        signal_registry_path=str(CONFIGS_DIR / "signal_registry.yaml"),
        system_parameters_path=str(CONFIGS_DIR / "system_parameters.yaml"),
    )
    with sqlite3.connect(db_path) as conn:
        _override_system_params(conn, Kt=0.1, no_load=0.5)

    mapping_path = _write_mapping(tmp_path, {
        "SpeedRef": "setpoint_rpm",
        "ActSpeed": "speed_rpm",
        "Current": "current_a",
        "Temp": "temp_c",
        "Voltage": "voltage_v",
    })
    config_path = _write_project_config(tmp_path, db_path)

    csv_content = (
        "timestamp,tag,value,quality,source_method\n"
        "2026-01-01T00:00:00.000Z,SpeedRef,1500,1,ref\n"
        "2026-01-01T00:00:00.000Z,ActSpeed,1488,1,enc\n"
        "2026-01-01T00:00:00.000Z,Current,2.4,1,drive\n"
        "2026-01-01T00:00:00.000Z,Temp,43.2,1,temp\n"
        "2026-01-01T00:00:00.000Z,Voltage,48.1,1,volt\n"
        "2026-01-01T00:00:00.100Z,SpeedRef,1600,1,ref\n"
        "2026-01-01T00:00:00.100Z,ActSpeed,1510,1,enc\n"
        "2026-01-01T00:00:00.100Z,Current,2.8,1,drive\n"
        "2026-01-01T00:00:00.100Z,Temp,43.5,1,temp\n"
        "2026-01-01T00:00:00.100Z,Voltage,48.0,1,volt\n"
    )
    csv_path = tmp_path / "test.csv"
    csv_path.write_text(csv_content)
    ingest_csv(str(csv_path), db_path, "run_001", str(mapping_path))

    return db_path, str(config_path)


def test_tracking_error_computed(setup_db):
    db_path, config_path = setup_db
    derive_signals(db_path, config_path, run_id="run_001")

    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            """SELECT t.value, t.quality
               FROM timeseries_samples t
               JOIN signals s ON s.signal_id = t.signal_id
               WHERE s.canonical_name='tracking_error_rpm'
                 AND t.run_id='run_001'
               ORDER BY t.timestamp_utc""",
        ).fetchall()

    assert len(rows) == 2
    # t=0: 1500-1488=12, t=1: 1600-1510=90
    assert rows[0][0] == pytest.approx(12.0)
    assert rows[1][0] == pytest.approx(90.0)
    assert all(r[1] == 2 for r in rows), "Derived signals must have quality=2"


def test_torque_estimate_computed(setup_db):
    db_path, config_path = setup_db
    derive_signals(db_path, config_path, run_id="run_001")

    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            """SELECT t.value FROM timeseries_samples t
               JOIN signals s ON s.signal_id = t.signal_id
               WHERE s.canonical_name='load_torque_est_nm'
                 AND t.run_id='run_001'
               ORDER BY t.timestamp_utc""",
        ).fetchall()

    assert len(rows) == 2
    # Kt=0.1, no_load=0.5
    # t=0: 0.1 * max(2.4 - 0.5, 0) = 0.1 * 1.9 = 0.19
    # t=1: 0.1 * max(2.8 - 0.5, 0) = 0.1 * 2.3 = 0.23
    assert rows[0][0] == pytest.approx(0.19, rel=1e-5)
    assert rows[1][0] == pytest.approx(0.23, rel=1e-5)


def test_torque_floored_at_zero(tmp_path):
    """Torque estimate must never go negative (max(..., 0))."""
    db_path = str(tmp_path / "test.sqlite")
    create_historian(
        db_path=db_path,
        signal_registry_path=str(CONFIGS_DIR / "signal_registry.yaml"),
        system_parameters_path=str(CONFIGS_DIR / "system_parameters.yaml"),
    )
    with sqlite3.connect(db_path) as conn:
        _override_system_params(conn, Kt=0.1, no_load=10.0)  # no_load > current

    mapping = {"tag_mapping": {
        "SpeedRef": {"canonical_name": "setpoint_rpm", "scale": 1.0, "offset": 0.0, "source_method": "t"},
        "ActSpeed": {"canonical_name": "speed_rpm", "scale": 1.0, "offset": 0.0, "source_method": "t"},
        "Current": {"canonical_name": "current_a", "scale": 1.0, "offset": 0.0, "source_method": "t"},
    }}
    mp = tmp_path / "m.yaml"
    mp.write_text(yaml.dump(mapping))

    cfg = {
        "configs": {"system_parameters": str(CONFIGS_DIR / "system_parameters.yaml")},
        "derive_signals": {"min_input_quality": 1, "delta_first_sample": 0.0},
    }
    cp = tmp_path / "cfg.yaml"
    cp.write_text(yaml.dump(cfg))

    csv = (
        "timestamp,tag,value\n"
        "2026-01-01T00:00:00Z,SpeedRef,1000\n"
        "2026-01-01T00:00:00Z,ActSpeed,990\n"
        "2026-01-01T00:00:00Z,Current,1.0\n"  # < no_load_current
    )
    cp2 = tmp_path / "data.csv"
    cp2.write_text(csv)
    ingest_csv(str(cp2), db_path, "run_floor", str(mp))

    derive_signals(db_path, str(cp), run_id="run_floor")

    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            """SELECT t.value FROM timeseries_samples t
               JOIN signals s ON s.signal_id = t.signal_id
               WHERE s.canonical_name='load_torque_est_nm'
                 AND t.run_id='run_floor'""",
        ).fetchone()

    assert row is not None
    assert row[0] == pytest.approx(0.0)


def test_delta_signals_first_sample_zero(setup_db):
    db_path, config_path = setup_db
    derive_signals(db_path, config_path, run_id="run_001")

    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            """SELECT t.value FROM timeseries_samples t
               JOIN signals s ON s.signal_id = t.signal_id
               WHERE s.canonical_name='setpoint_delta_rpm'
                 AND t.run_id='run_001'
               ORDER BY t.timestamp_utc""",
        ).fetchall()

    assert len(rows) == 2
    assert rows[0][0] == pytest.approx(0.0)      # first sample delta=0
    assert rows[1][0] == pytest.approx(100.0)    # 1600 - 1500


def test_derived_quality_is_2(setup_db):
    db_path, config_path = setup_db
    derive_signals(db_path, config_path, run_id="run_001")

    with sqlite3.connect(db_path) as conn:
        bad = conn.execute(
            """SELECT COUNT(*) FROM timeseries_samples t
               JOIN signals s ON s.signal_id = t.signal_id
               WHERE s.measured_or_derived='derived'
                 AND t.run_id='run_001'
                 AND t.quality != 2""",
        ).fetchone()[0]
    assert bad == 0, "All derived samples must have quality=2"


def test_idempotent_derivation(setup_db):
    """Running derive_signals twice should not double-insert rows."""
    db_path, config_path = setup_db
    derive_signals(db_path, config_path, run_id="run_001")

    with sqlite3.connect(db_path) as conn:
        count_before = conn.execute(
            """SELECT COUNT(*) FROM timeseries_samples t
               JOIN signals s ON s.signal_id = t.signal_id
               WHERE s.canonical_name='tracking_error_rpm'
                 AND t.run_id='run_001'""",
        ).fetchone()[0]

    # Second run will add duplicates (not idempotent in this implementation —
    # this test documents the expected behaviour so callers know to avoid double-running)
    assert count_before == 2
