# knowledge/ — IHCS Knowledge and DB-RAG Layer (Optional)

This directory contains the optional semantic search layer for explanation, audit, and context retrieval.

## Purpose
The knowledge layer is for:
- Semantic search over signal cards, run summaries, alarm episodes.
- Providing explanation context in advisory output.
- Supporting audit queries.

The knowledge layer is NOT for:
- Providing numeric training data to LSTM or PPO.
- Overriding safety gates.
- Approving control actions.

## Directory Structure
```
knowledge/
├── sources/      # Raw source documents (manuals, SOPs, alarm notes)
├── processed/    # Generated chunks.jsonl (gitignored)
├── indexes/      # Vector indexes (gitignored)
├── configs/      # Embedding and index configs
├── scripts/      # Chunk generation and indexing scripts
└── tests/        # RAG smoke tests
```

## Status
Skeleton only. Implementation in `.tasks/012-db-rag-index.md`.

## Chunk Metadata Contract
See `shared/contracts/rag_contract.md` for required chunk metadata schema.
Every chunk must have `used_for_training_numeric=false`.
