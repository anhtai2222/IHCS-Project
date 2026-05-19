"""Smoke tests for DB-RAG chunk generation and retrieval."""

import json
import sqlite3
import tempfile
from pathlib import Path

import pytest

from Phase_1_PC_Training.db.create_historian import create_historian


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_db_with_data(tmp_path: Path) -> Path:
    """Create a historian DB, seed it with a run and some samples."""
    db_path = tmp_path / "test.sqlite"
    signal_registry = tmp_path / "signal_registry.yaml"
    signal_registry.write_text(
        "signals:\n"
        "  - canonical_name: speed_rpm\n"
        "    unit: rpm\n"
        "    description: Motor shaft speed\n"
        "    measured_or_derived: measured\n"
        "    required: true\n"
        "    quality_flag_default: 0\n"
        "    model_usage: input\n"
        "  - canonical_name: temp_c\n"
        "    unit: degC\n"
        "    description: Motor temperature\n"
        "    measured_or_derived: measured\n"
        "    required: false\n"
        "    quality_flag_default: 0\n"
        "    model_usage: input\n"
    )
    create_historian(str(db_path), signal_registry_path=str(signal_registry))

    conn = sqlite3.connect(str(db_path))
    # Insert a run — schema: runs(run_id, created_at_utc, source_file, description, status)
    conn.execute("""
        INSERT OR IGNORE INTO runs
            (run_id, created_at_utc, source_file, description, status)
        VALUES ('run_001', '2026-01-01T00:00:00', 'sample.csv', 'smoke test run', 'active')
    """)
    # Insert some errors — schema: ingestion_errors(run_id, row_number, raw_row, error_type,
    #                                                error_message, timestamp_utc)
    conn.execute("""
        INSERT OR IGNORE INTO ingestion_errors
            (run_id, row_number, raw_row, error_type, error_message, timestamp_utc)
        VALUES ('run_001', 5, 'unknown_tag,99', 'unknown_tag', 'Unknown tag', '2026-01-01T00:00:01')
    """)
    # Insert some timeseries — schema uses signal_id (INTEGER PK)
    speed_id = conn.execute(
        "SELECT signal_id FROM signals WHERE canonical_name='speed_rpm'"
    ).fetchone()[0]
    for i in range(10):
        conn.execute("""
            INSERT INTO timeseries_samples
                (run_id, signal_id, timestamp_utc, value, quality, source_method)
            VALUES ('run_001', ?, ?, ?, 1, 'measured')
        """, (speed_id, f"2026-01-01T00:00:{i:02d}", 1400.0 + i * 5))
    conn.commit()
    conn.close()
    return db_path


# ---------------------------------------------------------------------------
# generate_chunks tests
# ---------------------------------------------------------------------------

def test_generate_chunks_creates_file(tmp_path):
    from Phase_1_PC_Training.db_rag.generate_chunks import generate_chunks
    db_path = _make_db_with_data(tmp_path)
    out_path = tmp_path / "chunks.jsonl"
    result = generate_chunks(str(db_path), str(out_path))
    assert out_path.exists()
    assert result["total"] > 0


def test_chunks_invariants_always_false(tmp_path):
    from Phase_1_PC_Training.db_rag.generate_chunks import generate_chunks
    db_path = _make_db_with_data(tmp_path)
    out_path = tmp_path / "chunks.jsonl"
    generate_chunks(str(db_path), str(out_path))
    with open(out_path) as f:
        for line in f:
            chunk = json.loads(line)
            assert chunk["used_for_training_numeric"] is False, \
                f"used_for_training_numeric=True in chunk {chunk['chunk_id']}"
            assert chunk["advisory_only"] is True, \
                f"advisory_only=False in chunk {chunk['chunk_id']}"


def test_chunks_have_required_fields(tmp_path):
    from Phase_1_PC_Training.db_rag.generate_chunks import generate_chunks
    db_path = _make_db_with_data(tmp_path)
    out_path = tmp_path / "chunks.jsonl"
    generate_chunks(str(db_path), str(out_path))
    required = {"chunk_id", "chunk_type", "source_type", "text",
                "used_for_training_numeric", "advisory_only"}
    with open(out_path) as f:
        for line in f:
            chunk = json.loads(line)
            for field in required:
                assert field in chunk, f"Missing field '{field}' in chunk {chunk.get('chunk_id')}"


def test_no_raw_timeseries_rows_in_chunks(tmp_path):
    """Chunks must never contain raw time-series rows (per rag_contract.md)."""
    from Phase_1_PC_Training.db_rag.generate_chunks import generate_chunks
    db_path = _make_db_with_data(tmp_path)
    out_path = tmp_path / "chunks.jsonl"
    generate_chunks(str(db_path), str(out_path))
    with open(out_path) as f:
        for line in f:
            chunk = json.loads(line)
            # chunk_type must not be a raw timeseries row type
            assert chunk["chunk_type"] != "raw_timeseries", \
                f"Raw timeseries row found in chunk {chunk['chunk_id']}"
            # text should not contain hundreds of numeric rows
            assert len(chunk["text"]) < 10000, \
                f"Chunk text suspiciously large: {len(chunk['text'])} chars"


def test_signal_cards_generated(tmp_path):
    from Phase_1_PC_Training.db_rag.generate_chunks import generate_chunks
    db_path = _make_db_with_data(tmp_path)
    out_path = tmp_path / "chunks.jsonl"
    result = generate_chunks(str(db_path), str(out_path))
    assert result["by_type"].get("signal_card", 0) >= 1


def test_run_summary_generated(tmp_path):
    from Phase_1_PC_Training.db_rag.generate_chunks import generate_chunks
    db_path = _make_db_with_data(tmp_path)
    out_path = tmp_path / "chunks.jsonl"
    result = generate_chunks(str(db_path), str(out_path))
    assert result["by_type"].get("run_summary", 0) >= 1


def test_event_episode_generated(tmp_path):
    from Phase_1_PC_Training.db_rag.generate_chunks import generate_chunks
    db_path = _make_db_with_data(tmp_path)
    out_path = tmp_path / "chunks.jsonl"
    result = generate_chunks(str(db_path), str(out_path))
    assert result["by_type"].get("event_episode", 0) >= 1


def test_training_dataset_summary_chunk(tmp_path):
    from Phase_1_PC_Training.db_rag.generate_chunks import generate_chunks
    db_path = _make_db_with_data(tmp_path)
    out_path = tmp_path / "chunks.jsonl"
    processed_dir = tmp_path / "processed"
    processed_dir.mkdir()
    (processed_dir / "feature_list.json").write_text(json.dumps(["speed_rpm", "temp_c"]))
    (processed_dir / "split_config.json").write_text(json.dumps({
        "train_frac": 0.7, "val_frac": 0.15, "test_frac": 0.15
    }))

    result = generate_chunks(str(db_path), str(out_path), processed_dir=str(processed_dir))
    assert result["by_type"].get("training_dataset_summary", 0) >= 1


# ---------------------------------------------------------------------------
# Retrieval tests (no-dependency path)
# ---------------------------------------------------------------------------

def test_retriever_unavailable_when_no_index(tmp_path):
    from Phase_1_PC_Training.db_rag.retrieval import RAGRetriever
    retriever = RAGRetriever(str(tmp_path / "nonexistent"))
    ok = retriever.load()
    assert ok is False
    assert retriever.available is False


def test_retriever_returns_empty_list_when_unavailable(tmp_path):
    from Phase_1_PC_Training.db_rag.retrieval import RAGRetriever
    retriever = RAGRetriever(str(tmp_path / "nonexistent"))
    retriever.load()
    results = retriever.retrieve("motor temperature anomaly")
    assert results == []


def test_retriever_rag_context_block_unavailable(tmp_path):
    from Phase_1_PC_Training.db_rag.retrieval import RAGRetriever
    retriever = RAGRetriever(str(tmp_path / "nonexistent"))
    retriever.load()
    ctx = retriever.rag_context_block("test query")
    assert ctx["status"] == "unavailable"
    assert ctx["sources"] == []


def test_retriever_rag_context_block_has_invariants(tmp_path):
    """Even if sources are returned, invariants must hold."""
    from Phase_1_PC_Training.db_rag.retrieval import RAGRetriever
    retriever = RAGRetriever(str(tmp_path / "nonexistent"))
    retriever.load()
    ctx = retriever.rag_context_block("test")
    for source in ctx["sources"]:
        assert source.get("used_for_training_numeric") is False
        assert source.get("advisory_only") is True
