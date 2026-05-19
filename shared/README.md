# shared/ — IHCS Shared Contracts and Safety Rules

This directory contains contracts and safety rules shared between Phase 1 and Phase 2.

## contracts/
Interface contracts for each data format and component boundary:
- `raw_plc_csv_contract.md` — raw input CSV format
- `dataset_acquisition_contract.md` — canonical signal definitions
- `signal_registry_contract.md` — signal registry schema
- `historian_contract.md` — SQLite historian schema
- `derived_signal_contract.md` — derived signal formulas and provenance
- `artifact_contract.md` — artifact package structure and manifest
- `advisory_contract.md` — Phase 2 advisory JSON format
- `rag_contract.md` — RAG chunk metadata format

## safety/
Non-negotiable safety rules:
- `advisory_only.md` — Phase 2 advisory-only policy
- `safety_invariants.md` — all safety invariants that must never be violated

**All implementing agents must read `shared/safety/` before implementing any Phase 2 component.**
