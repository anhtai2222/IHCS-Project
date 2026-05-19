"""Compute and store derived signals in the IHCS SQLite historian."""

import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import yaml


QUALITY_DERIVED = 2


def load_config(config_path: str) -> dict:
    with open(config_path) as f:
        return yaml.safe_load(f)


def derive_signals(db_path: str, config_path: str, run_id: str | None = None) -> dict:
    """
    Compute and insert derived signals for one or all runs.

    Returns a summary dict.
    """
    cfg = load_config(config_path)
    sys_params_path = cfg.get("configs", {}).get(
        "system_parameters", "Phase_1_PC_Training/configs/system_parameters.yaml"
    )
    derive_cfg = cfg.get("derive_signals", {})
    min_quality = int(derive_cfg.get("min_input_quality", 1))
    delta_first = derive_cfg.get("delta_first_sample", 0.0)

    sys_params = _load_system_parameters(db_path)

    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys=ON")
        signal_ids = _load_signal_ids(conn)
        run_ids = [run_id] if run_id else _all_run_ids(conn)
        summary = {"runs_processed": 0, "signals_derived": {}}

        for rid in run_ids:
            counts = _derive_for_run(conn, rid, signal_ids, sys_params,
                                     min_quality, delta_first)
            summary["runs_processed"] += 1
            for sig, cnt in counts.items():
                summary["signals_derived"][sig] = (
                    summary["signals_derived"].get(sig, 0) + cnt
                )

        conn.commit()

    _write_derivation_report(db_path, summary, run_ids, sys_params)
    return summary


def _load_system_parameters(db_path: str) -> dict:
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT param_key, param_value FROM system_parameters"
        ).fetchall()
    params = {k: v for k, v in rows}

    def _float(key: str, default=None):
        val = params.get(key)
        if val is None or val == "[TBD]":
            return default
        try:
            return float(val)
        except (ValueError, TypeError):
            return default

    return {
        "Kt": _float("Kt"),
        "no_load_current_a": _float("no_load_current_a"),
    }


def _load_signal_ids(conn) -> dict[str, int]:
    return {
        row[0]: row[1]
        for row in conn.execute("SELECT canonical_name, signal_id FROM signals")
    }


def _all_run_ids(conn) -> list[str]:
    return [row[0] for row in conn.execute("SELECT run_id FROM runs")]


def _pivot_run(conn, run_id: str, signal_ids: dict[str, int],
               min_quality: int) -> dict[str, dict[str, float]]:
    """
    Return {timestamp_utc: {canonical_name: value}} for a run.
    Only includes samples with quality >= min_quality.
    """
    rows = conn.execute(
        """SELECT s.canonical_name, t.timestamp_utc, t.value
           FROM timeseries_samples t
           JOIN signals s ON s.signal_id = t.signal_id
           WHERE t.run_id = ? AND t.quality >= ?
           ORDER BY t.timestamp_utc""",
        (run_id, min_quality),
    ).fetchall()

    pivoted: dict[str, dict[str, float]] = {}
    for name, ts, val in rows:
        if ts not in pivoted:
            pivoted[ts] = {}
        pivoted[ts][name] = val
    return pivoted


def _derive_for_run(
    conn,
    run_id: str,
    signal_ids: dict[str, int],
    sys_params: dict,
    min_quality: int,
    delta_first: float | None,
) -> dict[str, int]:
    pivoted = _pivot_run(conn, run_id, signal_ids, min_quality)
    timestamps = sorted(pivoted.keys())
    counts: dict[str, int] = {}

    prev: dict[str, float] = {}

    for ts in timestamps:
        row = pivoted[ts]

        # tracking_error_rpm = setpoint_rpm - speed_rpm
        if "setpoint_rpm" in row and "speed_rpm" in row:
            _insert_derived(conn, run_id, signal_ids, "tracking_error_rpm",
                            ts, row["setpoint_rpm"] - row["speed_rpm"],
                            "setpoint_rpm - speed_rpm")
            counts["tracking_error_rpm"] = counts.get("tracking_error_rpm", 0) + 1

        # load_torque_est_nm = Kt * max(current_a - no_load_current_a, 0)
        if "current_a" in row:
            kt = sys_params.get("Kt")
            i_no_load = sys_params.get("no_load_current_a")
            if kt is not None and i_no_load is not None:
                est = kt * max(row["current_a"] - i_no_load, 0.0)
                _insert_derived(conn, run_id, signal_ids, "load_torque_est_nm",
                                ts, est,
                                "Kt*max(current_a-no_load_current_a,0)")
                counts["load_torque_est_nm"] = counts.get("load_torque_est_nm", 0) + 1

        # setpoint_delta_rpm
        if "setpoint_rpm" in row:
            delta = (row["setpoint_rpm"] - prev["setpoint_rpm"]
                     if "setpoint_rpm" in prev
                     else (delta_first if delta_first is not None else 0.0))
            _insert_derived(conn, run_id, signal_ids, "setpoint_delta_rpm",
                            ts, delta, "setpoint_rpm[t]-setpoint_rpm[t-1]")
            counts["setpoint_delta_rpm"] = counts.get("setpoint_delta_rpm", 0) + 1

        # speed_delta_rpm
        if "speed_rpm" in row:
            delta = (row["speed_rpm"] - prev["speed_rpm"]
                     if "speed_rpm" in prev
                     else (delta_first if delta_first is not None else 0.0))
            _insert_derived(conn, run_id, signal_ids, "speed_delta_rpm",
                            ts, delta, "speed_rpm[t]-speed_rpm[t-1]")
            counts["speed_delta_rpm"] = counts.get("speed_delta_rpm", 0) + 1

        prev = {k: v for k, v in row.items()}

    return counts


def _insert_derived(conn, run_id: str, signal_ids: dict[str, int],
                    canonical_name: str, ts: str, value: float,
                    source_method: str) -> None:
    signal_id = signal_ids.get(canonical_name)
    if signal_id is None:
        return
    conn.execute(
        """INSERT INTO timeseries_samples
           (run_id, signal_id, timestamp_utc, value, quality, source_method)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (run_id, signal_id, ts, value, QUALITY_DERIVED, source_method),
    )


def _write_derivation_report(db_path: str, summary: dict,
                              run_ids: list[str], sys_params: dict) -> None:
    report_path = Path("Phase_1_PC_Training/data/processed/derivation_report.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "db_path": db_path,
        "run_ids": run_ids,
        "system_parameters_used": {
            "Kt": str(sys_params.get("Kt", "[TBD]")),
            "no_load_current_a": str(sys_params.get("no_load_current_a", "[TBD]")),
        },
        "signals_derived": summary.get("signals_derived", {}),
        "runs_processed": summary.get("runs_processed", 0),
    }
    report_path.write_text(json.dumps(report, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compute derived signals and store in IHCS historian"
    )
    parser.add_argument("--db", required=True)
    parser.add_argument("--config",
                        default="Phase_1_PC_Training/configs/project.yaml")
    parser.add_argument("--run-id", default=None,
                        help="Specific run_id to process (default: all runs)")
    args = parser.parse_args()

    summary = derive_signals(
        db_path=args.db,
        config_path=args.config,
        run_id=args.run_id,
    )
    print(f"Derived signals: {summary}")


if __name__ == "__main__":
    main()
