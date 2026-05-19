# CONTENT_STRATEGY.md — IHCS Knowledge and Documentation Strategy

---

## Purpose
This file defines what documentation and knowledge artifacts are created, maintained, and distributed in IHCS.

---

## Documentation Layers

### 1. Agent Workflow Memory (`docs/workflow/`)
Persistent markdown files for agents. Not exposed to end users.
- Always append-only.
- Agents must read before starting and update after completing each task.

### 2. Technical Documentation (`docs/technical/`)
System architecture, data flow, safety, and deployment docs.
- Targeted at engineers implementing or maintaining the system.

### 3. Contracts (`shared/contracts/`)
Interface contracts between phases and components.
- Must be respected by all implementing agents.
- Changes require a DECISION_LOG entry.

### 4. Safety Documentation (`shared/safety/`)
Non-negotiable safety rules and invariants.
- Must be read before implementing any Phase 2 component.

### 5. RAG Knowledge Layer (`knowledge/`)
Optional semantic search layer for operators and auditors.
- Sources: manuals, SOPs, alarm notes, model cards, deployment logs, SQLite summaries.
- NOT used as numeric training data.
- NOT used to override safety gates.

---

## RAG Content Policy
RAG chunks may include:
- Signal cards (description, units, acquisition method).
- Run summaries (statistics, anomaly episodes).
- Event/alarm episodes.
- Label segments.
- PPO scenario summaries.
- Model artifact summaries.
- Technical manuals and SOPs.

RAG chunks must NOT include:
- Raw time-series rows (too large, not semantically useful).
- Data used as LSTM/PPO numeric training data.
- Any content that could override safety decisions.

Each chunk must have `used_for_training_numeric=false` in metadata.

---

## Notes
_Add content strategy updates below_
