"""
Generate RAG chunks from SQLite historian for search/explanation/audit.

Chunks are semantic summaries only — never raw time-series rows.
Every chunk has: used_for_training_numeric=false, advisory_only=true.

Per rag_contract.md, allowed sources:
  - signal_card: per-signal stats from historian
  - run_summary: per-run summary
  - event_episode: ingestion error episodes
  - training_dataset_summary: exported dataset metadata
  - model_artifact_summary: model card content
"""

import json
import sqlite3
import uuid
from pathlib import Path
from typing import Iterator


_INVARIANTS = {"used_for_training_numeric": False, "advisory_only": True}


def _chunk(chunk_type: str, source_type: str, text: str, **kwargs) -> dict:
    base = {
        "chunk_id": str(uuid.uuid4()),
        "chunk_type": chunk_type,
        "source_type": source_type,
        "run_id": None,
        "time_start_utc": None,
        "time_end_utc": None,
        "signal_names": [],
        "text": text,
        "stats": {},
        "sql_ref": {"query_name": None, "params": {}},
    }
    base.update(kwargs)
    base.update(_INVARIANTS)
    return base


def generate_signal_cards(conn: sqlite3.Connection) -> Iterator[dict]:
    # Schema: signals(signal_id, canonical_name, unit, description, measured_or_derived,
    #                  required, model_usage)
    cur = conn.execute("""
        SELECT s.canonical_name, s.unit, s.description, s.measured_or_derived,
               s.required, s.model_usage
        FROM signals s
        ORDER BY s.canonical_name
    """)
    for row in cur:
        name, unit, desc, kind, required, usage = row

        stats = {}
        try:
            stat_cur = conn.execute("""
                SELECT COUNT(*), MIN(ts.value), MAX(ts.value), AVG(ts.value)
                FROM timeseries_samples ts
                JOIN signals s2 ON ts.signal_id = s2.signal_id
                WHERE s2.canonical_name = ? AND ts.quality >= 1
            """, (name,))
            n, lo, hi, avg = stat_cur.fetchone()
            if n and n > 0:
                stats = {"count": n, "min": lo, "max": hi, "avg": avg}
        except Exception:
            pass

        text_parts = [f"Signal: {name}"]
        if desc:
            text_parts.append(f"Description: {desc}")
        if unit:
            text_parts.append(f"Unit: {unit}")
        if kind:
            text_parts.append(f"Type: {kind}")
        if usage:
            text_parts.append(f"Model usage: {usage}")
        if stats.get("count"):
            text_parts.append(
                f"Data: {stats['count']} samples, "
                f"range [{stats['min']:.3f} – {stats['max']:.3f}] {unit or ''}, "
                f"mean {stats['avg']:.3f}"
            )

        yield _chunk(
            chunk_type="signal_card",
            source_type="sqlite_historian",
            text="\n".join(text_parts),
            signal_names=[name],
            stats=stats,
            sql_ref={"query_name": "signal_card", "params": {"canonical_name": name}},
        )


def generate_run_summaries(conn: sqlite3.Connection) -> Iterator[dict]:
    # Schema: runs(run_id, created_at_utc, source_file, description, status)
    cur = conn.execute("""
        SELECT r.run_id, r.description, r.created_at_utc, r.source_file, r.status
        FROM runs r
        ORDER BY r.created_at_utc
    """)
    for row in cur:
        run_id, desc, created, source_file, status = row

        n_samples = 0
        n_errors = 0
        t_start = t_end = None
        try:
            stats_row = conn.execute("""
                SELECT
                    (SELECT COUNT(*) FROM timeseries_samples WHERE run_id = ?) AS n_samples,
                    (SELECT MIN(timestamp_utc) FROM timeseries_samples WHERE run_id = ?) AS t_start,
                    (SELECT MAX(timestamp_utc) FROM timeseries_samples WHERE run_id = ?) AS t_end,
                    (SELECT COUNT(*) FROM ingestion_errors WHERE run_id = ?) AS n_errors
            """, (run_id, run_id, run_id, run_id)).fetchone()
            if stats_row:
                n_samples = stats_row[0] or 0
                t_start = stats_row[1]
                t_end = stats_row[2]
                n_errors = stats_row[3] or 0
        except Exception:
            pass

        text = (
            f"Ingestion run: {run_id}\n"
            f"Status: {status or 'unknown'}\n"
            f"Created: {created}\n"
            f"Samples: {n_samples}, Errors: {n_errors}"
        )
        if desc:
            text += f"\nDescription: {desc}"
        if source_file:
            text += f"\nSource file: {source_file}"
        if t_start:
            text += f"\nTime range: {t_start} to {t_end}"

        yield _chunk(
            chunk_type="run_summary",
            source_type="sqlite_historian",
            run_id=run_id,
            time_start_utc=t_start,
            time_end_utc=t_end,
            text=text,
            stats={"sample_count": n_samples, "error_count": n_errors},
            sql_ref={"query_name": "run_summary", "params": {"run_id": run_id}},
        )


def generate_event_episodes(conn: sqlite3.Connection) -> Iterator[dict]:
    """Generate chunks for error episodes from ingestion_errors."""
    # Schema: ingestion_errors(id, run_id, row_number, raw_row, error_type,
    #                           error_message, timestamp_utc)
    try:
        cur = conn.execute("""
            SELECT ie.run_id, ie.error_type, ie.error_message,
                   ie.raw_row, ie.timestamp_utc
            FROM ingestion_errors ie
            ORDER BY ie.run_id, ie.timestamp_utc
            LIMIT 500
        """)
        rows = cur.fetchall()
    except Exception:
        return

    if not rows:
        return

    by_run: dict = {}
    for run_id, err_type, msg, raw_row, ts in rows:
        by_run.setdefault(run_id, []).append((err_type, msg, raw_row, ts))

    for run_id, events in by_run.items():
        sample_lines = []
        for err_type, msg, raw_row, ts in events[:10]:
            sample_lines.append(f"  [{err_type}] {msg} at {ts}")

        text = (
            f"Event episode in run {run_id}: {len(events)} error(s)\n"
            + "\n".join(sample_lines)
        )
        if len(events) > 10:
            text += f"\n  ... and {len(events) - 10} more"

        yield _chunk(
            chunk_type="event_episode",
            source_type="sqlite_historian",
            run_id=run_id,
            text=text,
            stats={"event_count": len(events)},
            sql_ref={"query_name": "ingestion_errors_by_run", "params": {"run_id": run_id}},
        )


def generate_training_dataset_summary(processed_dir: str | Path) -> Iterator[dict]:
    processed = Path(processed_dir)

    split_cfg_path = processed / "split_config.json"
    data_quality_path = processed / "data_quality_report.json"
    feature_list_path = processed / "feature_list.json"
    window_cfg_path = processed / "window_config.json"

    if not feature_list_path.exists():
        return

    with open(feature_list_path) as f:
        features = json.load(f)

    stats = {}
    text_parts = ["Training dataset summary for Phase 1 IHCS pipeline."]
    text_parts.append(f"Features ({len(features)}): {', '.join(features)}")

    if split_cfg_path.exists():
        with open(split_cfg_path) as f:
            split = json.load(f)
        text_parts.append(
            f"Split: train={split.get('train_frac', '?')}, "
            f"val={split.get('val_frac', '?')}, test={split.get('test_frac', '?')}"
        )
        stats["split"] = split

    if window_cfg_path.exists():
        with open(window_cfg_path) as f:
            wcfg = json.load(f)
        text_parts.append(
            f"Window size: {wcfg.get('window_size', '?')}, stride: {wcfg.get('stride', '?')}"
        )
        stats["window"] = wcfg

    if data_quality_path.exists():
        with open(data_quality_path) as f:
            dq = json.load(f)
        text_parts.append(f"Data quality: {json.dumps(dq, indent=None)}")
        stats["data_quality"] = dq

    yield _chunk(
        chunk_type="training_dataset_summary",
        source_type="sqlite_historian",
        signal_names=features,
        text="\n".join(text_parts),
        stats=stats,
        sql_ref={"query_name": "training_dataset_summary", "params": {}},
    )


def generate_model_artifact_summary(artifact_dir: str | Path) -> Iterator[dict]:
    adir = Path(artifact_dir)
    manifest_path = adir / "manifest.json"
    model_card_path = adir / "model_card.md"

    if not manifest_path.exists():
        return

    with open(manifest_path) as f:
        manifest = json.load(f)

    text_parts = [
        f"Model artifact: {manifest.get('artifact_name')} v{manifest.get('artifact_version')}",
        f"Target device: {manifest.get('target_device')}",
        f"Safety mode: {manifest.get('safety_mode')}",
        f"PLC write allowed: {manifest.get('plc_write_allowed')}",
        f"Human approval required: {manifest.get('human_approval_required')}",
        f"Created: {manifest.get('created_at_utc')}",
    ]

    if model_card_path.exists():
        card = model_card_path.read_text()
        text_parts.append("--- Model Card ---")
        text_parts.append(card[:2000])

    yield _chunk(
        chunk_type="model_artifact_summary",
        source_type="model_card",
        text="\n".join(text_parts),
        stats={"version": manifest.get("artifact_version")},
        sql_ref={"query_name": None, "params": {}},
    )


def generate_chunks(
    db_path: str,
    output_path: str,
    processed_dir: str | None = None,
    artifact_dir: str | None = None,
) -> dict:
    """
    Generate chunks.jsonl from SQLite historian.

    Returns: dict with chunk_count by type.
    """
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    counts: dict[str, int] = {}
    total = 0

    conn = sqlite3.connect(db_path)
    generators: list[tuple[str, Iterator[dict]]] = [
        ("signal_card", generate_signal_cards(conn)),
        ("run_summary", generate_run_summaries(conn)),
        ("event_episode", generate_event_episodes(conn)),
    ]

    if processed_dir:
        generators.append(
            ("training_dataset_summary", generate_training_dataset_summary(processed_dir))
        )
    if artifact_dir:
        generators.append(
            ("model_artifact_summary", generate_model_artifact_summary(artifact_dir))
        )

    with open(output, "w") as f:
        for label, gen in generators:
            for chunk in gen:
                assert chunk["used_for_training_numeric"] is False
                assert chunk["advisory_only"] is True
                f.write(json.dumps(chunk) + "\n")
                counts[label] = counts.get(label, 0) + 1
                total += 1

    conn.close()
    return {"total": total, "by_type": counts, "output_path": str(output)}


if __name__ == "__main__":
    import sys
    db = sys.argv[1] if len(sys.argv) > 1 else "Phase_1_PC_Training/data/historian/ihcs.sqlite"
    out = sys.argv[2] if len(sys.argv) > 2 else "knowledge/processed/chunks.jsonl"
    result = generate_chunks(db, out)
    print(json.dumps(result, indent=2))
