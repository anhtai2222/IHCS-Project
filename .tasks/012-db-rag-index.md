# 012-db-rag-index.md — DB-RAG Semantic Index (Optional)

## Goal
Build an optional semantic index from SQLite summaries for search, explanation, and audit.

## Status
PENDING (Optional — may be deferred to v1.1, see OPEN_QUESTIONS #20)

## Prerequisites
- Task 006+ completed (SQLite has data).

## Instructions
1. Read `shared/contracts/rag_contract.md` — chunk metadata schema.
2. Implement `Phase_1_PC_Training/db_rag/generate_chunks.py`:
   - Query SQLite for signal summaries, run summaries, event episodes.
   - Generate `chunks.jsonl` with required metadata.
   - Each chunk must have `used_for_training_numeric=false` and `advisory_only=true`.
   - Do NOT embed raw time-series rows.
3. Implement `Phase_1_PC_Training/db_rag/build_index.py`:
   - Embed chunks using a local embedding model.
   - Build a vector index (FAISS or ChromaDB).
   - Save index to `knowledge/indexes/`.
4. Implement `Phase_1_PC_Training/db_rag/retrieval.py`:
   - Query index by text → return top-k chunks.
5. Write smoke tests.

## Output Files
```
Phase_1_PC_Training/db_rag/generate_chunks.py
Phase_1_PC_Training/db_rag/build_index.py
Phase_1_PC_Training/db_rag/retrieval.py
Phase_1_PC_Training/db_rag/__init__.py
Phase_1_PC_Training/tests/test_rag_smoke.py
knowledge/processed/chunks.jsonl  (gitignored)
knowledge/indexes/                 (gitignored)
```

## Acceptance Criteria
- [ ] Chunks generated with required metadata schema.
- [ ] Each chunk has `used_for_training_numeric=false`.
- [ ] No raw time-series rows embedded directly.
- [ ] Index builds without error.
- [ ] Retrieval returns relevant chunks.
- [ ] Tests pass.

## Safety Notes
- RAG is for search/explanation/audit only.
- RAG output cannot override safety fields in advisory JSON.
- RAG must fail gracefully if index is missing at Phase 2 runtime.
