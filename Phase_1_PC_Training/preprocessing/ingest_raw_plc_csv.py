"""Validate and ingest raw PLC CSV into the IHCS SQLite historian."""

import argparse
import csv
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

import yaml


class TagMapping(NamedTuple):
    canonical_name: str
    scale: float
    offset: float
    source_method: str


def load_tag_mapping(mapping_path: str) -> dict[str, TagMapping]:
    """Load plc_tag_mapping.yaml → {plc_tag: TagMapping}."""
    with open(mapping_path) as f:
        cfg = yaml.safe_load(f)
    result: dict[str, TagMapping] = {}
    for tag, spec in (cfg.get("tag_mapping") or {}).items():
        result[tag] = TagMapping(
            canonical_name=spec["canonical_name"],
            scale=float(spec.get("scale", 1.0)),
            offset=float(spec.get("offset", 0.0)),
            source_method=spec.get("source_method", ""),
        )
    return result


def ingest_csv(
    csv_path: str,
    db_path: str,
    run_id: str,
    mapping_path: str,
    description: str = "",
) -> dict:
    """
    Ingest a raw PLC CSV file into the historian.

    Returns a summary dict with counts of ingested and errored rows.
    """
    tag_mapping = load_tag_mapping(mapping_path)

    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys=ON")
        _ensure_run(conn, run_id, csv_path, description)
        signal_cache = _load_signal_cache(conn)

        ingested = 0
        errors = 0

        with open(csv_path, newline="") as f:
            reader = csv.DictReader(f)
            _validate_headers(reader.fieldnames or [])

            for row_num, row in enumerate(reader, start=2):
                error = _ingest_row(
                    conn, row, row_num, run_id,
                    tag_mapping, signal_cache,
                )
                if error:
                    errors += 1
                else:
                    ingested += 1

        conn.commit()

    print(f"Ingestion complete: run_id={run_id}, ingested={ingested}, errors={errors}")
    return {"run_id": run_id, "ingested": ingested, "errors": errors}


def _ensure_run(conn, run_id: str, source_file: str, description: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """INSERT OR IGNORE INTO runs (run_id, created_at_utc, source_file, description, status)
           VALUES (?, ?, ?, ?, 'active')""",
        (run_id, now, source_file, description),
    )


def _load_signal_cache(conn) -> dict[str, int]:
    """Return {canonical_name: signal_id} for all registered signals."""
    return {
        row[0]: row[1]
        for row in conn.execute("SELECT canonical_name, signal_id FROM signals")
    }


def _validate_headers(fieldnames: list[str]) -> None:
    required = {"timestamp", "tag", "value"}
    missing = required - set(fieldnames)
    if missing:
        raise ValueError(f"CSV missing required columns: {missing}")


def _ingest_row(
    conn,
    row: dict,
    row_num: int,
    run_id: str,
    tag_mapping: dict[str, TagMapping],
    signal_cache: dict[str, int],
) -> str | None:
    """
    Validate and insert a single CSV row. Returns error message or None on success.
    """
    raw_tag = row.get("tag", "").strip()
    raw_value = row.get("value", "").strip()
    raw_ts = row.get("timestamp", "").strip()
    quality_str = row.get("quality", "1").strip()
    source_method = row.get("source_method", "").strip()

    # Validate timestamp
    try:
        _parse_timestamp(raw_ts)
    except ValueError as e:
        return _log_error(conn, run_id, row_num, row, "bad_timestamp", str(e))

    # Validate value
    try:
        raw_float = float(raw_value)
    except (ValueError, TypeError):
        return _log_error(conn, run_id, row_num, row, "bad_value",
                          f"Cannot parse value: {raw_value!r}")

    # Parse quality
    try:
        quality = int(float(quality_str)) if quality_str else 1
    except (ValueError, TypeError):
        quality = 1

    # Quality=0 → log error, do not store
    if quality == 0:
        return _log_error(conn, run_id, row_num, row, "bad_quality",
                          "quality=0 (invalid_or_bad)")

    # Map tag
    mapping = tag_mapping.get(raw_tag)
    if mapping is None:
        return _log_error(conn, run_id, row_num, row, "unknown_tag",
                          f"Tag {raw_tag!r} not in plc_tag_mapping.yaml")

    canonical_name = mapping.canonical_name
    signal_id = signal_cache.get(canonical_name)
    if signal_id is None:
        return _log_error(conn, run_id, row_num, row, "unknown_signal",
                          f"Canonical name {canonical_name!r} not in signals table")

    # Apply scale and offset
    value = raw_float * mapping.scale + mapping.offset

    # Use CSV source_method if present, else from mapping
    effective_source = source_method or mapping.source_method

    conn.execute(
        """INSERT INTO timeseries_samples
           (run_id, signal_id, timestamp_utc, value, quality, source_method)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (run_id, signal_id, raw_ts, value, quality, effective_source),
    )
    return None


def _parse_timestamp(ts: str) -> datetime:
    """Parse ISO 8601 UTC timestamp, raise ValueError if invalid."""
    if not ts:
        raise ValueError("Empty timestamp")
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"Unparseable timestamp: {ts!r}")


def _log_error(conn, run_id: str, row_num: int, row: dict,
               error_type: str, message: str) -> str:
    conn.execute(
        """INSERT INTO ingestion_errors
           (run_id, row_number, raw_row, error_type, error_message)
           VALUES (?, ?, ?, ?, ?)""",
        (run_id, row_num, json.dumps(row), error_type, message),
    )
    return message


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest raw PLC CSV into IHCS historian")
    parser.add_argument("--input", required=True, help="Path to raw CSV file")
    parser.add_argument("--db", required=True, help="Path to SQLite DB file")
    parser.add_argument("--run-id", required=True, help="Run identifier")
    parser.add_argument("--mapping",
                        default="Phase_1_PC_Training/configs/plc_tag_mapping.yaml")
    parser.add_argument("--description", default="")
    args = parser.parse_args()

    ingest_csv(
        csv_path=args.input,
        db_path=args.db,
        run_id=args.run_id,
        mapping_path=args.mapping,
        description=args.description,
    )


if __name__ == "__main__":
    main()
