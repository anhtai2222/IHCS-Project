"""Tests for the raw-source profiling and real-ingestion chain.

Covers `profile_raw_source.py`, `ingest_bench_csv.py`, the computed signals in
`derive_signals.py`, and the CSV-driven path in `identify_plant.py`.

[2026-08-04] The `synthesize_dataset.py` tests were removed with the generator
itself (archived to `archive/synthesis_legacy/`). The real acquisition file has
temporal structure, so trajectories are no longer generated. What replaced those
tests are the ingestion tests below, which pin the transformations the raw file
actually requires: clock unwrapping, uniform resampling, and command-register
despiking. See docs/technical/REAL_DATASET_FEATURE_SPEC.md.
"""

import csv
import json
import math
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest
import yaml

from Phase_1_PC_Training.db.create_historian import create_historian
from Phase_1_PC_Training.identification.identify_plant import collect_data_from_csv
from Phase_1_PC_Training.preprocessing.derive_signals import derive_signals
from Phase_1_PC_Training.preprocessing.ingest_raw_plc_csv import ingest_csv
from Phase_1_PC_Training.preprocessing.profile_raw_source import profile_raw_csv
from Phase_1_PC_Training.preprocessing.ingest_bench_csv import (
    build_setpoint,
    despike_register,
    ingest_bench_csv,
    ingest_bench_sources,
    parse_absolute_iso,
    parse_elapsed_mm_ss,
    resample_uniform,
)

CONFIGS_DIR = Path("Phase_1_PC_Training/configs")
SYSTEM_PARAMS = CONFIGS_DIR / "system_parameters.yaml"
SIGNAL_REGISTRY = CONFIGS_DIR / "signal_registry.yaml"
RAW_SOURCE_MAPPING = CONFIGS_DIR / "raw_source_mapping.yaml"


# ----------------------------------------------------------------------
# profile_raw_source
# ----------------------------------------------------------------------

def _write_wide_csv(path: Path, columns: dict[str, np.ndarray], n: int) -> Path:
    start = datetime(2026, 6, 20, 6, 0, 0, tzinfo=timezone.utc)
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Time"] + list(columns))
        for i in range(n):
            ts = (start + timedelta(seconds=i)).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
            writer.writerow([ts] + [f"{columns[c][i]:.6g}" for c in columns])
    return path


def test_profiler_flags_white_noise_as_unusable(tmp_path):
    """The whole point of the profiler: refuse to call i.i.d. noise a time series."""
    rng = np.random.default_rng(0)
    n = 2000
    csv_path = _write_wide_csv(
        tmp_path / "noise.csv",
        {"A": rng.uniform(0, 14, n), "B": rng.uniform(20, 250, n)},
        n,
    )
    profile = profile_raw_csv(
        csv_path,
        output_json=tmp_path / "p.json",
        output_md=tmp_path / "p.md",
    )
    assert profile["temporally_structured"] is False
    assert profile["usable_as_training_timeseries"] is False
    assert all(not c["temporally_structured"] for c in profile["columns"].values())


def test_profiler_detects_real_temporal_structure(tmp_path):
    """An AR(1) series must be recognised as structured, or the check is vacuous."""
    rng = np.random.default_rng(1)
    n = 2000
    x = np.zeros(n)
    for i in range(1, n):
        x[i] = 0.9 * x[i - 1] + rng.normal(0, 1)
    csv_path = _write_wide_csv(tmp_path / "ar1.csv", {"A": x}, n)
    profile = profile_raw_csv(
        csv_path, output_json=tmp_path / "p.json", output_md=tmp_path / "p.md"
    )
    assert profile["temporally_structured"] is True
    assert profile["columns"]["A"]["autocorr"]["lag_1"] > 0.8


def test_profiler_flags_dead_and_redundant_columns(tmp_path):
    rng = np.random.default_rng(2)
    n = 500
    v = rng.uniform(1, 14, n)
    i = rng.uniform(0.02, 0.25, n)
    csv_path = _write_wide_csv(
        tmp_path / "mix.csv",
        {"V": v, "I": i, "P": v * i, "DEAD": np.zeros(n)},
        n,
    )
    profile = profile_raw_csv(
        csv_path, output_json=tmp_path / "p.json", output_md=tmp_path / "p.md"
    )
    assert profile["dead_columns"] == ["DEAD"]
    identities = {x["target"] for x in profile["algebraic_identities"]}
    assert "P" in identities


def test_profiler_records_discrete_command_levels(tmp_path):
    rng = np.random.default_rng(3)
    n = 500
    levels = np.array([2000, 2500, 3000, 4095], dtype=float)
    csv_path = _write_wide_csv(
        tmp_path / "cmd.csv", {"D8116": rng.choice(levels, n)}, n
    )
    profile = profile_raw_csv(
        csv_path, output_json=tmp_path / "p.json", output_md=tmp_path / "p.md"
    )
    assert profile["columns"]["D8116"]["discrete_levels"] == sorted(levels.tolist())


def test_profiler_measures_sample_period(tmp_path):
    rng = np.random.default_rng(4)
    n = 200
    csv_path = _write_wide_csv(tmp_path / "t.csv", {"A": rng.normal(size=n)}, n)
    profile = profile_raw_csv(
        csv_path, output_json=tmp_path / "p.json", output_md=tmp_path / "p.md"
    )
    assert profile["timing"]["median_dt_s"] == pytest.approx(1.0)
    assert profile["timing"]["is_uniform"] is True


# ----------------------------------------------------------------------
# ingest_bench_csv — the transformations the raw file requires
# ----------------------------------------------------------------------

#: Header of the current acquisition format (`ai_training_data6/7.csv`).
#: Column order deliberately differs from the canonical signal order — that
#: mismatch is exactly what `_read_headered` exists to resolve, and writing the
#: header out literally keeps these fixtures honest about it.
BENCH_HEADER = ["Time", "INA_V", "INA_A", "INA_W", "D120", "D8116"]

BENCH_START = datetime(2026, 8, 7, 19, 18, 39, tzinfo=timezone.utc)


def _write_bench_csv(
    path: Path,
    rows: list[tuple[float, float, float, int]],
    start: datetime = BENCH_START,
    period_s: float = 1.0,
    header: list[str] | None = BENCH_HEADER,
) -> Path:
    """Write a bench CSV in the 2026-08-08 format.

    ``rows`` are ``(speed_rpm, voltage_v, current_a, cmd_register)`` in
    canonical order; this helper reorders them into the file's column layout and
    computes ``INA_W`` as the product, which is what the real logger does.
    """
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        if header is not None:
            w.writerow(header)
        for i, (speed, volt, cur, reg) in enumerate(rows):
            ts = (start + timedelta(seconds=i * period_s))
            w.writerow([
                ts.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                volt, cur, round(volt * cur, 4), speed, reg,
            ])
    return path


def test_elapsed_clock_is_unwrapped_at_the_hour_rollover():
    """The acquisition clock is MM:SS.f and restarts every 60 minutes.

    Without unwrapping, time runs backwards once per hour, which reverses the
    sample order and makes every dt meaningless.
    """
    secs, wraps = parse_elapsed_mm_ss(["59:58.0", "59:59.0", "00:00.0", "00:01.0"])
    assert wraps == 1
    assert list(np.diff(secs)) == pytest.approx([1.0, 1.0, 1.0])
    assert np.all(np.diff(secs) > 0)


def test_elapsed_clock_without_rollover_is_untouched():
    secs, wraps = parse_elapsed_mm_ss(["10:00.0", "10:00.5", "10:01.0"])
    assert wraps == 0
    assert secs == pytest.approx([0.0, 0.5, 1.0])


def test_resample_puts_samples_on_a_uniform_grid():
    """Every downstream consumer assumes a fixed dt; the raw file has 0.5-9.2 s."""
    t = np.array([0.0, 0.4, 1.2, 2.1, 2.6])
    ch = {"speed_rpm": np.array([100.0, 200.0, 300.0, 400.0, 500.0]),
          "cmd_register": np.array([10.0, 10.0, 20.0, 20.0, 20.0])}
    grid, cols, stats = resample_uniform(t, ch, period_s=1.0, max_fill_gap_s=5.0)
    assert list(np.diff(grid)) == pytest.approx([1.0, 1.0])
    # Bin 0 holds two samples -> mean; the register uses the median, never a
    # mean, because averaging two discrete levels invents a command.
    assert cols["speed_rpm"][0] == pytest.approx(150.0)
    assert cols["cmd_register"][0] == pytest.approx(10.0)
    assert stats["kept_samples"] == len(grid)


def test_resample_drops_gaps_longer_than_the_fill_limit():
    """Inventing 9 s of a conveyor's trajectory is the generation this removes."""
    t = np.array([0.0, 1.0, 12.0, 13.0])
    ch = {"speed_rpm": np.array([100.0, 110.0, 120.0, 130.0])}
    grid, cols, stats = resample_uniform(t, ch, period_s=1.0, max_fill_gap_s=3.0)
    assert stats["empty_bins"] >= 9
    # The 10 s hole must not be forward-filled into fabricated samples.
    assert len(grid) == 4
    assert stats["kept_samples"] == 4


def test_register_despike_repairs_a_glitch_but_keeps_a_real_stop():
    """A zero-command while the motor still spins is a bad read, not a command.

    The source file contains `3506 -> 0 -> 3506` inside 1.6 s with speed holding
    at 982 RPM. Left in, each glitch injects a phantom full-scale step into
    setpoint_rpm and a fictitious ~980 RPM tracking error.
    """
    register = np.array([3506.0, 0.0, 3506.0,      # glitch: motor never stopped
                         3506.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0])   # real stop
    speed = np.array([982.0, 982.0, 981.0,
                      980.0, 700.0, 400.0, 120.0, 10.0, 0.0, 0.0])
    fixed, quality, stats = despike_register(
        register, speed, period_s=1.0, max_glitch_s=3.0,
        speed_still_turning_rpm=100.0,
    )
    assert stats["glitch_runs_repaired"] == 1
    assert stats["samples_repaired"] == 1
    assert fixed[1] == 3506.0            # repaired to the previously held value
    assert quality[1] == 2               # flagged, not hidden
    assert stats["genuine_stops_preserved"] == 1
    assert list(fixed[4:]) == [0.0] * 6  # the real stop survives untouched


def test_setpoint_lookup_follows_the_measured_register_curve():
    """The register commands VOLTAGE, so a single linear rpm scale misrepresents it.

    [2026-08-08] Re-pinned against `ai_training_data6/7.csv`. The previous
    expectations came from `ai_training_data4.csv`, where register 3204 gave
    809 RPM / 20.63 V and the response saturated above 3314. On the current
    acquisition the same register gives ~964 RPM / 23.9 V and the response is
    linear across the whole commanded 2780-3200 span — the rail is never
    reached. Nothing about the lookup mechanism changed; the plant's scaling did.
    """
    calib = yaml.safe_load(RAW_SOURCE_MAPPING.read_text())["command_calibration"]
    reg = np.array([2785.0, 3005.0, 3195.0, 0.0])
    setpoint, voltage = build_setpoint(reg, calib)

    assert setpoint[0] == pytest.approx(130.0, abs=1.0)
    assert setpoint[1] == pytest.approx(484.0, abs=1.0)
    assert setpoint[2] == pytest.approx(955.0, abs=1.0)
    # A commanded zero is a stop, not the lowest anchor's 130 RPM.
    assert setpoint[3] == 0.0 and voltage[3] == 0.0
    # Monotonic in both speed and voltage across the commanded span.
    assert setpoint[0] < setpoint[1] < setpoint[2]
    assert voltage[0] < voltage[1] < voltage[2]
    assert voltage[2] == pytest.approx(23.94, abs=0.2)


def test_setpoint_clamps_above_the_measured_register_range():
    """2780-3200 is all this acquisition covers; beyond it the lookup clamps.

    Recorded as a test because the clamp is silent and easy to mistake for a
    real plateau: a future file that commands 3500 will read as 955 RPM rather
    than erroring, so the calibration must be re-measured first.
    """
    calib = yaml.safe_load(RAW_SOURCE_MAPPING.read_text())["command_calibration"]
    setpoint, voltage = build_setpoint(np.array([3500.0, 3854.0]), calib)
    assert setpoint[0] == setpoint[1] == pytest.approx(964.0, abs=1.0)
    assert voltage[0] == voltage[1]


def test_absolute_clock_is_parsed_without_unwrapping():
    """The current files carry a real wall clock; there is no rollover to undo."""
    secs, start = parse_absolute_iso([
        "2026-08-07 21:03:52.385",
        "2026-08-07 21:03:53.386",
        "2026-08-07 21:03:54.386",
    ])
    assert start == datetime(2026, 8, 7, 21, 3, 52, 385000)
    assert secs == pytest.approx([0.0, 1.001, 2.001], abs=1e-3)


def test_ingest_bench_csv_writes_an_ingestable_long_csv(tmp_path):
    rows = [(900 + (k % 5), 23.0, 0.03, 3195) for k in range(120)]
    src = _write_bench_csv(tmp_path / "raw.csv", rows)
    report = ingest_bench_csv(
        csv_path=str(src),
        mapping_path=str(RAW_SOURCE_MAPPING),
        long_csv_out=str(tmp_path / "long.csv"),
        wide_csv_out=str(tmp_path / "wide.csv"),
        report_out=str(tmp_path / "report.json"),
    )
    assert report["rows_raw"] == 120
    assert set(report["signals_written"]) == {
        "speed_rpm", "voltage_v", "current_a", "setpoint_rpm"
    }
    header = open(tmp_path / "long.csv").readline().strip().split(",")
    assert header == ["timestamp", "tag", "value", "quality", "source_method"]
    # The acquisition's own wall clock reaches the historian, rather than being
    # re-anchored to a configured start time.
    first_ts = open(tmp_path / "long.csv").readlines()[1].split(",")[0]
    assert first_ts.startswith("2026-08-07T19:18:39")


def test_ingest_bench_csv_ignores_the_redundant_power_column(tmp_path):
    """`INA_W` is exactly `INA_V * INA_A`, so it must not reach the historian.

    The canonical `power_w` is computed by `derive_signals` from voltage and
    current. Ingesting the logger's copy as well would put the same quantity in
    the feature set twice under two provenances.
    """
    src = _write_bench_csv(
        tmp_path / "raw.csv", [(900, 23.0, 0.03, 3195) for _ in range(60)]
    )
    report = ingest_bench_csv(
        csv_path=str(src), mapping_path=str(RAW_SOURCE_MAPPING),
        long_csv_out=str(tmp_path / "long.csv"),
        wide_csv_out=str(tmp_path / "wide.csv"),
        report_out=str(tmp_path / "r.json"),
    )
    assert "power_w" not in report["signals_written"]
    assert "INA_W" not in open(tmp_path / "long.csv").read()


def test_ingest_bench_csv_rejects_a_malformed_row(tmp_path):
    src = _write_bench_csv(tmp_path / "bad.csv", [(900, 24.8, 0.03, 3195)])
    # Truncate the single data row so it no longer matches the header width.
    lines = open(src).read().splitlines()
    Path(src).write_text(lines[0] + "\n" + ",".join(lines[1].split(",")[:4]) + "\n")
    with pytest.raises(ValueError, match="expected 6 columns"):
        ingest_bench_csv(
            csv_path=str(src), mapping_path=str(RAW_SOURCE_MAPPING),
            long_csv_out=str(tmp_path / "l.csv"),
            wide_csv_out=str(tmp_path / "w.csv"),
            report_out=str(tmp_path / "r.json"),
        )


def test_ingest_bench_csv_rejects_an_unmapped_header_column(tmp_path):
    """A renamed channel must fail loudly, not become a silently-missing feature."""
    src = _write_bench_csv(
        tmp_path / "raw.csv", [(900, 23.0, 0.03, 3195) for _ in range(10)],
        header=["Time", "INA_V", "INA_A", "INA_W", "D120", "D9999"],
    )
    with pytest.raises(ValueError, match="D9999"):
        ingest_bench_csv(
            csv_path=str(src), mapping_path=str(RAW_SOURCE_MAPPING),
            long_csv_out=str(tmp_path / "l.csv"),
            wide_csv_out=str(tmp_path / "w.csv"),
            report_out=str(tmp_path / "r.json"),
        )


# ----------------------------------------------------------------------
# derived signals
# ----------------------------------------------------------------------

@pytest.fixture
def derived_db(tmp_path):
    """Ingest a short REAL-format bench run and derive every signal from it."""
    db_path = str(tmp_path / "t.sqlite")
    create_historian(
        db_path=db_path,
        signal_registry_path=str(SIGNAL_REGISTRY),
        system_parameters_path=str(SYSTEM_PARAMS),
    )

    # A plausible bench trace: a command step part-way through, speed following
    # voltage, and current as a small noisy draw.
    rng = np.random.default_rng(3)
    rows = []
    for k in range(300):
        reg = 3005 if k < 150 else 3195
        volt = 12.60 if k < 150 else 23.94
        speed = volt * 38.53 + rng.normal(0, 2.0)
        cur = 0.029 + rng.normal(0, 0.004)
        rows.append((round(speed), round(volt, 3), max(cur, 0.0), reg))
    src = _write_bench_csv(tmp_path / "raw.csv", rows)

    report = ingest_bench_csv(
        csv_path=str(src),
        mapping_path=str(RAW_SOURCE_MAPPING),
        long_csv_out=str(tmp_path / "long.csv"),
        wide_csv_out=str(tmp_path / "wide.csv"),
        report_out=str(tmp_path / "report.json"),
    )
    ingest_csv(
        csv_path=report["outputs"]["long_csv"],
        db_path=db_path,
        run_id="r1",
        mapping_path=str(CONFIGS_DIR / "plc_tag_mapping.yaml"),
    )
    project = tmp_path / "project.yaml"
    project.write_text(yaml.dump({
        "configs": {"system_parameters": str(SYSTEM_PARAMS)},
        "derive_signals": {
            "min_input_quality": 1,
            "delta_first_sample": 0.0,
            "current_filter_window_s": 15.0,
            "default_dt_s": 1.0,
        },
    }))
    derive_signals(db_path=db_path, config_path=str(project), run_id="r1")
    return db_path


def _wide(db_path: str) -> dict[str, dict[str, float]]:
    """{timestamp: {signal: value}} for the whole DB."""
    out: dict[str, dict[str, float]] = {}
    with sqlite3.connect(db_path) as conn:
        for name, ts, val in conn.execute(
            "SELECT s.canonical_name, t.timestamp_utc, t.value FROM timeseries_samples t "
            "JOIN signals s ON s.signal_id=t.signal_id ORDER BY t.timestamp_utc"
        ):
            out.setdefault(ts, {})[name] = val
    return out


def test_power_w_is_exactly_voltage_times_current(derived_db):
    for row in _wide(derived_db).values():
        assert row["power_w"] == pytest.approx(row["voltage_v"] * row["current_a"])


def test_accel_matches_speed_delta_over_dt(derived_db):
    rows = _wide(derived_db)
    for ts in sorted(rows)[1:]:
        row = rows[ts]
        # dt is 1 s for this run, so accel and delta coincide numerically.
        assert row["accel_rpm_s"] == pytest.approx(row["speed_delta_rpm"], abs=1e-9)


def test_speed_per_volt_is_finite_everywhere(derived_db):
    """A NaN or inf here would poison the scaler and every window containing it."""
    for row in _wide(derived_db).values():
        assert math.isfinite(row["speed_per_volt_rpm_v"])
        if row["voltage_v"] > 1.0:
            assert row["speed_per_volt_rpm_v"] == pytest.approx(
                row["speed_rpm"] / row["voltage_v"]
            )


def test_filtered_current_tracks_a_trailing_window(derived_db):
    """current_lp15_a must be a TRAILING mean — Phase 2 computes it online and
    cannot see future samples, so a centred window would be unimplementable."""
    rows = _wide(derived_db)
    ordered = [rows[ts] for ts in sorted(rows)]
    raw = [r["current_a"] for r in ordered]
    for k, row in enumerate(ordered):
        window = raw[max(0, k - 14): k + 1]
        assert row["current_lp15_a"] == pytest.approx(
            sum(window) / len(window), rel=1e-9
        )


def test_current_ripple_is_the_trailing_spread(derived_db):
    rows = _wide(derived_db)
    ordered = [rows[ts] for ts in sorted(rows)]
    raw = [r["current_a"] for r in ordered]
    assert ordered[0]["current_ripple_a"] == pytest.approx(0.0)
    for k, row in enumerate(ordered[1:], start=1):
        window = raw[max(0, k - 14): k + 1]
        assert row["current_ripple_a"] == pytest.approx(
            float(np.std(window, ddof=1)), rel=1e-9
        )
    # It must not be a constant — that is what a dead feature looks like.
    values = np.array([r["current_ripple_a"] for r in ordered])
    assert values.std() > 0.0


def test_removed_signals_are_no_longer_derived(derived_db):
    """The five features that were degenerate on real data must be gone.

    Each was silently useless rather than wrong, which is why they survived
    earlier audits — see REAL_DATASET_FEATURE_SPEC.md §5.
    """
    with sqlite3.connect(derived_db) as conn:
        for name in ("temp_c", "load_torque_est_nm", "mech_power_w",
                     "efficiency_est", "tracking_error_integral_rpm_s",
                     "resistance_est_ohm", "thermal_margin_c"):
            n = conn.execute(
                "SELECT COUNT(*) FROM timeseries_samples t "
                "JOIN signals s ON s.signal_id=t.signal_id "
                "WHERE s.canonical_name=?", (name,),
            ).fetchone()[0]
            assert n == 0, f"{name} is still being derived"


def test_safety_margins_track_configured_limits(derived_db):
    params = yaml.safe_load(SYSTEM_PARAMS.read_text())
    max_i = float(params["safety"]["max_safe_current_a"])
    for row in _wide(derived_db).values():
        assert row["current_margin_a"] == pytest.approx(max_i - row["current_a"])


def test_every_new_derived_signal_carries_quality_2(derived_db):
    """The pipeline-wide invariant: derive_signals output is always quality 2."""
    new_signals = [
        "power_w", "accel_rpm_s", "current_lp15_a", "current_ripple_a",
        "speed_per_volt_rpm_v", "current_margin_a",
    ]
    with sqlite3.connect(derived_db) as conn:
        for name in new_signals:
            rows = conn.execute(
                "SELECT DISTINCT t.quality FROM timeseries_samples t "
                "JOIN signals s ON s.signal_id=t.signal_id WHERE s.canonical_name=?",
                (name,),
            ).fetchall()
            assert rows, f"{name} was never derived"
            assert rows == [(2,)], f"{name} has quality {rows}, expected 2"


def test_derived_signals_are_registered_with_definitions():
    """Every new signal must be documented in the registry AND the DB schema."""
    registry = yaml.safe_load(SIGNAL_REGISTRY.read_text())
    names = {s["canonical_name"] for s in registry["signals"]}
    for name in ("power_w", "accel_rpm_s", "current_lp15_a",
                 "current_ripple_a", "speed_per_volt_rpm_v",
                 "current_margin_a"):
        assert name in names


def test_lstm_features_all_exist_in_registry():
    """dataset.yaml's feature list must not reference a signal nothing produces."""
    ds = yaml.safe_load((CONFIGS_DIR / "dataset.yaml").read_text())
    registry = yaml.safe_load(SIGNAL_REGISTRY.read_text())
    names = {s["canonical_name"] for s in registry["signals"]}
    for feature in ds["window"]["features"]:
        assert feature in names, f"feature {feature} is not a registered signal"


# ----------------------------------------------------------------------
# identify_plant — CSV path
# ----------------------------------------------------------------------

def _write_series_csv(path: Path, n: int, gap_at: int | None = None) -> Path:
    """A wide series with mild dynamics, in the columns identify_plant needs."""
    rng = np.random.default_rng(5)
    start = datetime(2026, 6, 20, 6, 0, 0, tzinfo=timezone.utc)
    speed, current_lp = 400.0, 0.15
    rows = []
    t = start
    for k in range(n):
        if gap_at is not None and k == gap_at:
            t += timedelta(seconds=600)  # a long acquisition gap
        # The rig is open loop: the command sets voltage and speed follows it.
        voltage = 10.0 + 2.5 * np.sin(k / 20.0)
        speed += 0.5 * (voltage * 39.27 - speed) + rng.normal(0, 0.5)
        current_lp = 0.02 + 0.1 * speed / 660.0
        rows.append({
            "timestamp_utc": t.isoformat(),
            "setpoint_rpm": voltage * 39.27, "speed_rpm": speed,
            "voltage_v": voltage, "current_a": current_lp,
            "current_lp15_a": current_lp,
        })
        t += timedelta(seconds=1)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return path


def test_identify_from_csv_returns_correct_shapes(tmp_path):
    csv_path = _write_series_csv(tmp_path / "s.csv", 500)
    X, U, X_plus, x_eq, u_eq, info = collect_data_from_csv(csv_path)
    assert X.shape[0] == 2 and U.shape[0] == 1
    assert X.shape == X_plus.shape == (2, U.shape[1])
    assert x_eq.shape == (2,) and u_eq.shape == (1,)
    assert info["pairs_used"] == 499


def test_identify_from_csv_drops_pairs_across_a_sampling_gap(tmp_path):
    """Differencing across a gap would teach the model dynamics that never happened."""
    csv_path = _write_series_csv(tmp_path / "gap.csv", 500, gap_at=250)
    _, _, _, _, _, info = collect_data_from_csv(csv_path)
    assert info["pairs_dropped_gap"] == 1
    assert info["pairs_used"] == 498


def test_identify_from_csv_excludes_labelled_anomalies(tmp_path):
    """The plant model must describe nominal operation, not faults."""
    csv_path = _write_series_csv(tmp_path / "s.csv", 500)
    stamps = [r["timestamp_utc"] for r in csv.DictReader(open(csv_path))]
    labels = tmp_path / "labels.csv"
    with open(labels, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["timestamp_utc", "is_anomaly"])
        w.writeheader()
        for i, ts in enumerate(stamps):
            w.writerow({"timestamp_utc": ts, "is_anomaly": 1 if 100 <= i < 150 else 0})

    _, _, _, _, _, info = collect_data_from_csv(csv_path, labels_path=labels)
    # 50 flagged samples invalidate the 50 pairs starting in them plus the one
    # pair ending on the first flagged sample.
    assert info["pairs_dropped_anomaly"] == 51
    assert info["pairs_used"] == 499 - 51


def test_identify_from_csv_rejects_missing_columns(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("timestamp_utc,speed_rpm\n2026-06-20T06:00:00+00:00,400\n")
    with pytest.raises(ValueError, match="missing required columns"):
        collect_data_from_csv(path)
