"""Tests for raw PLC CSV ingestion."""

import sqlite3
import textwrap
from pathlib import Path

import pytest
import yaml

from Phase_1_PC_Training.db.create_historian import create_historian
from Phase_1_PC_Training.preprocessing.ingest_raw_plc_csv import ingest_csv

CONFIGS_DIR = Path("Phase_1_PC_Training/configs")


def _write_mapping(tmp_path: Path, tags: dict) -> Path:
    """Write a minimal plc_tag_mapping.yaml for testing."""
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


def _write_csv(tmp_path: Path, content: str, name="test.csv") -> Path:
    p = tmp_path / name
    p.write_text(textwrap.dedent(content).lstrip())
    return p


@pytest.fixture
def db_and_mapping(tmp_path):
    db_path = str(tmp_path / "test.sqlite")
    create_historian(
        db_path=db_path,
        signal_registry_path=str(CONFIGS_DIR / "signal_registry.yaml"),
        system_parameters_path=str(CONFIGS_DIR / "system_parameters.yaml"),
    )
    mapping_path = _write_mapping(tmp_path, {
        "SpeedRef": "setpoint_rpm",
        "ActSpeed": "speed_rpm",
        "Current": "current_a",
        "Temp": "temp_c",
        "Voltage": "voltage_v",
    })
    return db_path, str(mapping_path)


def test_basic_ingestion(db_and_mapping, tmp_path):
    db_path, mapping_path = db_and_mapping
    csv_path = _write_csv(tmp_path, """
        timestamp,tag,value,quality,source_method
        2026-01-01T00:00:00.000Z,SpeedRef,1500,1,speed_ref
        2026-01-01T00:00:00.000Z,ActSpeed,1488,1,encoder
        2026-01-01T00:00:00.000Z,Current,2.4,1,drive_current
        2026-01-01T00:00:00.000Z,Temp,43.2,1,motor_temp
        2026-01-01T00:00:00.000Z,Voltage,48.1,1,bus_voltage
    """)
    result = ingest_csv(str(csv_path), db_path, "test_run_001", mapping_path)
    assert result["ingested"] == 5
    assert result["errors"] == 0

    with sqlite3.connect(db_path) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM timeseries_samples WHERE run_id='test_run_001'"
        ).fetchone()[0]
    assert count == 5


def test_minimal_csv_no_quality_column(db_and_mapping, tmp_path):
    db_path, mapping_path = db_and_mapping
    csv_path = _write_csv(tmp_path, """
        timestamp,tag,value
        2026-01-01T00:00:00.000Z,SpeedRef,1500
        2026-01-01T00:00:00.000Z,ActSpeed,1490
    """)
    result = ingest_csv(str(csv_path), db_path, "test_run_002", mapping_path)
    assert result["ingested"] == 2
    assert result["errors"] == 0

    with sqlite3.connect(db_path) as conn:
        qualities = [
            row[0]
            for row in conn.execute(
                "SELECT quality FROM timeseries_samples WHERE run_id='test_run_002'"
            )
        ]
    assert all(q == 1 for q in qualities)


def test_unknown_tag_logged_as_error(db_and_mapping, tmp_path):
    db_path, mapping_path = db_and_mapping
    csv_path = _write_csv(tmp_path, """
        timestamp,tag,value,quality
        2026-01-01T00:00:00.000Z,SpeedRef,1500,1
        2026-01-01T00:00:00.000Z,UNKNOWN_TAG,999,1
    """)
    result = ingest_csv(str(csv_path), db_path, "test_run_003", mapping_path)
    assert result["ingested"] == 1
    assert result["errors"] == 1

    with sqlite3.connect(db_path) as conn:
        err = conn.execute(
            "SELECT error_type FROM ingestion_errors WHERE run_id='test_run_003'"
        ).fetchone()
    assert err is not None
    assert err[0] == "unknown_tag"


def test_quality_zero_logged_as_error(db_and_mapping, tmp_path):
    db_path, mapping_path = db_and_mapping
    csv_path = _write_csv(tmp_path, """
        timestamp,tag,value,quality
        2026-01-01T00:00:00.000Z,SpeedRef,1500,0
    """)
    result = ingest_csv(str(csv_path), db_path, "test_run_004", mapping_path)
    assert result["ingested"] == 0
    assert result["errors"] == 1

    with sqlite3.connect(db_path) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM timeseries_samples WHERE run_id='test_run_004'"
        ).fetchone()[0]
    assert count == 0


def test_bad_value_logged_as_error(db_and_mapping, tmp_path):
    db_path, mapping_path = db_and_mapping
    csv_path = _write_csv(tmp_path, """
        timestamp,tag,value,quality
        2026-01-01T00:00:00.000Z,SpeedRef,not_a_number,1
    """)
    result = ingest_csv(str(csv_path), db_path, "test_run_005", mapping_path)
    assert result["ingested"] == 0
    assert result["errors"] == 1


def test_bad_timestamp_logged_as_error(db_and_mapping, tmp_path):
    db_path, mapping_path = db_and_mapping
    csv_path = _write_csv(tmp_path, """
        timestamp,tag,value,quality
        not-a-timestamp,SpeedRef,1500,1
    """)
    result = ingest_csv(str(csv_path), db_path, "test_run_006", mapping_path)
    assert result["ingested"] == 0
    assert result["errors"] == 1


def test_scale_and_offset_applied(tmp_path):
    """Verify scale and offset from mapping are applied to values."""
    db_path = str(tmp_path / "test_scale.sqlite")
    create_historian(
        db_path=db_path,
        signal_registry_path=str(CONFIGS_DIR / "signal_registry.yaml"),
        system_parameters_path=str(CONFIGS_DIR / "system_parameters.yaml"),
    )
    # Scale=10, offset=5 → 100 * 10 + 5 = 1005
    mapping = {"tag_mapping": {
        "RawRPM": {
            "canonical_name": "setpoint_rpm",
            "scale": 10.0,
            "offset": 5.0,
            "source_method": "test",
        }
    }}
    mapping_path = tmp_path / "scale_mapping.yaml"
    mapping_path.write_text(yaml.dump(mapping))

    csv_path = _write_csv(tmp_path, """
        timestamp,tag,value
        2026-01-01T00:00:00.000Z,RawRPM,100
    """, "scale_test.csv")

    ingest_csv(str(csv_path), db_path, "test_scale_001", str(mapping_path))

    with sqlite3.connect(db_path) as conn:
        value = conn.execute(
            "SELECT value FROM timeseries_samples WHERE run_id='test_scale_001'"
        ).fetchone()[0]
    assert value == pytest.approx(1005.0)


def test_run_created_in_runs_table(db_and_mapping, tmp_path):
    db_path, mapping_path = db_and_mapping
    csv_path = _write_csv(tmp_path, """
        timestamp,tag,value
        2026-01-01T00:00:00.000Z,SpeedRef,1500
    """)
    ingest_csv(str(csv_path), db_path, "test_run_007", mapping_path,
               description="test run")

    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT run_id, description FROM runs WHERE run_id='test_run_007'"
        ).fetchone()
    assert row is not None
    assert row[1] == "test run"
