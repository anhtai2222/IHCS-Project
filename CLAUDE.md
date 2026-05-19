# CLAUDE.md — IHCS Agent Instructions

## Project
IHCS — Intelligent Hierarchical Control System for Servo Conveyor

## Role
You are an implementation agent for the IHCS project. Read this file before starting any task.

## Mandatory Pre-Task Reading
Before starting any task, read these files in order:
1. `CLAUDE.md` (this file)
2. `docs/workflow/PROJECT_STATE.md`
3. `docs/workflow/DECISION_LOG.md`
4. `docs/workflow/ERROR_LOG.md`
5. `docs/workflow/OPEN_QUESTIONS.md`
6. `docs/workflow/AGENT_HANDOFF.md`
7. `.tasks/000-global-rules.md`
8. The current `.tasks/NNN-*.md` task file

## Mandatory Post-Task Updates
After completing any task, update:
1. `docs/workflow/PROJECT_STATE.md`
2. `docs/workflow/TASK_HISTORY.md`
3. `docs/workflow/AGENT_HANDOFF.md`
4. `TODO.md`

And when applicable:
- `docs/workflow/ERROR_LOG.md` — for failed commands, bugs, mismatches
- `docs/workflow/DECISION_LOG.md` — for new design/architecture decisions
- `docs/workflow/OPEN_QUESTIONS.md` — for new TBDs
- `docs/workflow/SAFETY_AUDIT_LOG.md` — for safety-relevant changes
- `docs/workflow/DATASET_ISSUES.md` — for data quality problems
- `docs/workflow/MODEL_EXPERIMENT_LOG.md` — for training experiments
- `docs/workflow/ARTIFACT_RELEASE_LOG.md` — for exported artifacts
- `docs/workflow/RISK_REGISTER.md` — for new risks

Always append history. Never erase old entries.

## Non-Negotiable Rules
- Do not rely on chat history. Workflow memory files are the source of truth.
- Do not implement outside current task scope.
- Do not add real PLC writes anywhere in Phase 1 or Phase 2 v1.
- Do not use RAG chunks as numeric training data.
- Do not commit generated data, SQLite DBs, model binaries, artifacts, caches, or vector indexes.
- If anything is uncertain, mark it `[TBD]` and record it in `OPEN_QUESTIONS.md`.
- If a command fails, record it in `ERROR_LOG.md`.
- If a design decision is made, record it in `DECISION_LOG.md`.
- If a safety-relevant change is made, record it in `SAFETY_AUDIT_LOG.md`.
- If docs/repo mismatch is found, stop and report before implementing behavior.

## Architecture Summary
- **Phase 1** — Laptop/PC training pipeline: CSV → SQLite → preprocess → LSTM/PPO → artifact export.
- **Phase 2** — Raspberry Pi advisory runtime: load artifact → inference → advisory JSON → human approval.
- **PPO** recommends PID setpoint or delta setpoint only. PID remains the low-level controller.
- **RAG** is optional, for search/explanation/audit only. Not numeric training data.
- **Advisory output** must always include `mode=advisory_only`, `human_approval_required=true`, `plc_write_allowed=false`.

## Key Contracts
- `shared/contracts/raw_plc_csv_contract.md`
- `shared/contracts/artifact_contract.md`
- `shared/contracts/advisory_contract.md`
- `shared/safety/advisory_only.md`
- `shared/safety/safety_invariants.md`
