"""Tests for SQLite historian schema creation."""

import sqlite3
import tempfile
from pathlib import Path

import pytest

from Phase_1_PC_Training.db.create_historian import create_historian, get_signal_id

CONFIGS_DIR = Path("Phase_1_PC_Training/configs")


@pytest.fixture
def tmp_db(tmp_path):
    db_path = str(tmp_path / "test_ihcs.sqlite")
    create_historian(
        db_path=db_path,
        signal_registry_path=str(CONFIGS_DIR / "signal_registry.yaml"),
        system_parameters_path=str(CONFIGS_DIR / "system_parameters.yaml"),
    )
    return db_path


def test_all_tables_exist(tmp_db):
    required_tables = [
        "runs", "signals", "signal_sources", "system_parameters",
        "derived_signal_definitions", "timeseries_samples", "events",
        "labels", "preprocessing_runs", "dataset_exports",
        "artifact_registry", "ingestion_errors",
    ]
    with sqlite3.connect(tmp_db) as conn:
        existing = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    for table in required_tables:
        assert table in existing, f"Missing table: {table}"


def test_canonical_signals_seeded(tmp_db):
    required = [
        # [2026-08-04] temp_c / load_torque_est_nm / setpoint_delta_rpm removed —
        # degenerate on real data, see REAL_DATASET_FEATURE_SPEC.md §5.
        "setpoint_rpm", "speed_rpm", "current_a", "voltage_v",
        "tracking_error_rpm", "speed_delta_rpm",
        "current_lp15_a", "current_ripple_a", "speed_per_volt_rpm_v",
    ]
    with sqlite3.connect(tmp_db) as conn:
        names = {
            row[0]
            for row in conn.execute("SELECT canonical_name FROM signals")
        }
    for name in required:
        assert name in names, f"Missing signal: {name}"


def test_derived_signals_have_definitions(tmp_db):
    derived = ["tracking_error_rpm", "speed_delta_rpm",
               "current_lp15_a", "current_ripple_a", "speed_per_volt_rpm_v"]
    with sqlite3.connect(tmp_db) as conn:
        for name in derived:
            sig_id = get_signal_id(conn, name)
            assert sig_id is not None, f"Signal not found: {name}"
            row = conn.execute(
                "SELECT formula FROM derived_signal_definitions WHERE signal_id=?",
                (sig_id,),
            ).fetchone()
            assert row is not None, f"No formula for derived signal: {name}"
            assert row[0], f"Empty formula for: {name}"


def test_system_parameters_seeded(tmp_db):
    required_keys = ["Kt", "no_load_current_a", "rated_current_a",
                     "max_safe_current_a"]
    with sqlite3.connect(tmp_db) as conn:
        keys = {
            row[0]
            for row in conn.execute("SELECT param_key FROM system_parameters")
        }
    for key in required_keys:
        assert key in keys, f"Missing system parameter: {key}"


def test_measured_vs_derived_flags(tmp_db):
    with sqlite3.connect(tmp_db) as conn:
        for name in ("tracking_error_rpm", "current_lp15_a"):
            row = conn.execute(
                "SELECT measured_or_derived FROM signals WHERE canonical_name=?",
                (name,),
            ).fetchone()
            assert row is not None
            assert row[0] == "derived", f"{name} should be derived"

        for name in ("setpoint_rpm", "speed_rpm", "current_a"):
            row = conn.execute(
                "SELECT measured_or_derived FROM signals WHERE canonical_name=?",
                (name,),
            ).fetchone()
            assert row is not None
            assert row[0] == "measured", f"{name} should be measured"


def test_timeseries_index_exists(tmp_db):
    with sqlite3.connect(tmp_db) as conn:
        indexes = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index'"
            )
        }
    assert "idx_ts_run_signal" in indexes


def test_create_twice_is_idempotent(tmp_db):
    """Running create_historian on an existing DB must not error or duplicate data."""
    create_historian(
        db_path=tmp_db,
        signal_registry_path=str(CONFIGS_DIR / "signal_registry.yaml"),
        system_parameters_path=str(CONFIGS_DIR / "system_parameters.yaml"),
    )
    with sqlite3.connect(tmp_db) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM signals WHERE canonical_name='speed_rpm'"
        ).fetchone()[0]
    assert count == 1, "Idempotent create should not duplicate signals"
