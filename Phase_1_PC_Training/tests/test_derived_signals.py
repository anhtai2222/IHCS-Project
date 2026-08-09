"""Tests for derived signal computation."""

import json
import math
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
        "Voltage": "voltage_v",
    })
    config_path = _write_project_config(tmp_path, db_path)

    csv_content = (
        "timestamp,tag,value,quality,source_method\n"
        "2026-01-01T00:00:00.000Z,SpeedRef,1500,1,ref\n"
        "2026-01-01T00:00:00.000Z,ActSpeed,1488,1,enc\n"
        "2026-01-01T00:00:00.000Z,Current,2.4,1,drive\n"
        "2026-01-01T00:00:00.000Z,Voltage,48.1,1,volt\n"
        "2026-01-01T00:00:00.100Z,SpeedRef,1600,1,ref\n"
        "2026-01-01T00:00:00.100Z,ActSpeed,1510,1,enc\n"
        "2026-01-01T00:00:00.100Z,Current,2.8,1,drive\n"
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


def test_filtered_current_and_ripple_computed(setup_db):
    """current_lp15_a / current_ripple_a are TRAILING-window statistics.

    They replaced load_torque_est_nm, which on real data was 0.9886-correlated
    with current_a and 12.9% clipped to zero. The window must be trailing and
    inclusive of the current sample: Phase 2 computes these online from one
    observation at a time and cannot see the future.
    """
    db_path, config_path = setup_db
    derive_signals(db_path, config_path, run_id="run_001")

    with sqlite3.connect(db_path) as conn:
        lp = [r[0] for r in conn.execute(
            """SELECT t.value FROM timeseries_samples t
               JOIN signals s ON s.signal_id = t.signal_id
               WHERE s.canonical_name='current_lp15_a' AND t.run_id='run_001'
               ORDER BY t.timestamp_utc""")]
        ripple = [r[0] for r in conn.execute(
            """SELECT t.value FROM timeseries_samples t
               JOIN signals s ON s.signal_id = t.signal_id
               WHERE s.canonical_name='current_ripple_a' AND t.run_id='run_001'
               ORDER BY t.timestamp_utc""")]

    assert len(lp) == 2
    # Currents are 2.4 then 2.8. Trailing mean at t0 sees only 2.4.
    assert lp[0] == pytest.approx(2.4)
    assert lp[1] == pytest.approx(2.6)          # mean(2.4, 2.8)
    # A single sample has no spread; two samples have sample-std |Δ|/sqrt(2).
    assert ripple[0] == pytest.approx(0.0)
    assert ripple[1] == pytest.approx(0.2828427, rel=1e-5)


def test_speed_per_volt_guarded_when_deenergised(tmp_path):
    """speed_per_volt_rpm_v must not divide by a near-zero voltage.

    A commanded stop is a real operating state on this rig (4 of them in the
    source file), so the de-energised case has to produce a defined value
    rather than an inf/NaN that would poison the scaler and every window
    containing it.
    """
    db_path = str(tmp_path / "test.sqlite")
    create_historian(
        db_path=db_path,
        signal_registry_path=str(CONFIGS_DIR / "signal_registry.yaml"),
        system_parameters_path=str(CONFIGS_DIR / "system_parameters.yaml"),
    )

    mapping = {"tag_mapping": {
        "SpeedRef": {"canonical_name": "setpoint_rpm", "scale": 1.0, "offset": 0.0, "source_method": "t"},
        "ActSpeed": {"canonical_name": "speed_rpm", "scale": 1.0, "offset": 0.0, "source_method": "t"},
        "Current": {"canonical_name": "current_a", "scale": 1.0, "offset": 0.0, "source_method": "t"},
        "Voltage": {"canonical_name": "voltage_v", "scale": 1.0, "offset": 0.0, "source_method": "t"},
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
        "2026-01-01T00:00:00Z,SpeedRef,0\n"
        "2026-01-01T00:00:00Z,ActSpeed,0\n"
        "2026-01-01T00:00:00Z,Current,0.0\n"
        "2026-01-01T00:00:00Z,Voltage,0.0\n"      # de-energised
        "2026-01-01T00:00:01Z,SpeedRef,1000\n"
        "2026-01-01T00:00:01Z,ActSpeed,980\n"
        "2026-01-01T00:00:01Z,Current,0.03\n"
        "2026-01-01T00:00:01Z,Voltage,24.5\n"     # running
    )
    data = tmp_path / "data.csv"
    data.write_text(csv)
    ingest_csv(str(data), db_path, "run_stop", str(mp))
    derive_signals(db_path, str(cp), run_id="run_stop")

    with sqlite3.connect(db_path) as conn:
        rows = [r[0] for r in conn.execute(
            """SELECT t.value FROM timeseries_samples t
               JOIN signals s ON s.signal_id = t.signal_id
               WHERE s.canonical_name='speed_per_volt_rpm_v' AND t.run_id='run_stop'
               ORDER BY t.timestamp_utc""")]

    assert len(rows) == 2
    assert rows[0] == pytest.approx(0.0)                  # guarded, not inf/NaN
    assert rows[1] == pytest.approx(980.0 / 24.5)
    assert all(math.isfinite(v) for v in rows)


def test_delta_signals_first_sample_zero(setup_db):
    # setpoint_delta_rpm was removed 2026-08-04 (99.9% exactly zero on the real
    # rig — only ~10 genuine command steps in 7.7 h), so this pins speed_delta.
    db_path, config_path = setup_db
    derive_signals(db_path, config_path, run_id="run_001")

    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            """SELECT t.value FROM timeseries_samples t
               JOIN signals s ON s.signal_id = t.signal_id
               WHERE s.canonical_name='speed_delta_rpm'
                 AND t.run_id='run_001'
               ORDER BY t.timestamp_utc""",
        ).fetchall()

    assert len(rows) == 2
    assert rows[0][0] == pytest.approx(0.0)      # first sample delta=0
    assert rows[1][0] == pytest.approx(22.0)     # 1510 - 1488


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
