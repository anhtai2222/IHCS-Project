# rag_contract.md — IHCS DB-RAG Chunk Contract

## Purpose
Defines the required metadata schema for RAG chunks and the rules for the RAG knowledge layer.

---

## Allowed RAG Sources
- Technical manuals and SOPs.
- Alarm notes and error code references.
- Model cards.
- Deployment logs.
- SQLite summaries (signal cards, run summaries, event episodes).
- PPO scenario summaries.
- Anomaly episode summaries.

## Forbidden RAG Sources
- Raw time-series rows (too large, not semantically useful).
- Data that would be used as LSTM/PPO numeric training data.

---

## Required Chunk Metadata Schema

```json
{
  "chunk_id": "string",
  "chunk_type": "signal_card | run_summary | event_episode | label_segment | anomaly_episode | training_dataset_summary | ppo_scenario_summary | model_artifact_summary",
  "source_type": "sqlite_historian | manual | sop | model_card | deployment_log",
  "run_id": "string or null",
  "time_start_utc": "ISO 8601 or null",
  "time_end_utc": "ISO 8601 or null",
  "signal_names": ["list of canonical signal names"],
  "text": "string — human-readable chunk content",
  "stats": {},
  "sql_ref": {
    "query_name": "string or null",
    "params": {}
  },
  "advisory_only": true,
  "used_for_training_numeric": false
}
```

---

## Invariants
- `used_for_training_numeric` must always be `false`.
- `advisory_only` must always be `true`.
- RAG retrieval results cannot override safety fields in advisory output.
- RAG cannot approve, initiate, or authorize control actions.
- RAG pipeline has no PLC write path.

---

## DB-RAG Flow
```
SQLite historian
 └─> SQL views / summaries
      └─> chunks.jsonl (with metadata above)
           └─> embeddings
                └─> local vector index (e.g. FAISS or ChromaDB)
                     └─> retrieval
                          └─> optional SQL back-reference for live stats
                               └─> explanation / audit context in advisory output
```

---

## Chunk Types

| Type | Description |
|------|-------------|
| `signal_card` | Description and stats for one canonical signal |
| `run_summary` | Summary statistics for one ingestion run |
| `event_episode` | A segment around an alarm or event |
| `label_segment` | A labeled segment (e.g. anomaly, steady-state) |
| `anomaly_episode` | A detected anomaly episode |
| `training_dataset_summary` | Summary of exported training dataset |
| `ppo_scenario_summary` | Summary of a PPO training scenario |
| `model_artifact_summary` | Model card and metrics for a trained model |
