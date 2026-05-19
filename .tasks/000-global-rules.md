# 000-global-rules.md — IHCS Global Rules (Read Before Every Task)

These rules apply to every agent, every task, every stage.

---

## Architecture Rules
- **Phase 1** runs on laptop/PC only.
- **Phase 2** runs on Raspberry Pi only.
- **SQLite** is the canonical historian. Raw PLC CSV is input transport only.
- **PPO** recommends PID setpoint or delta setpoint only.
- **Phase 2 v1** is advisory-only. Human approval is mandatory.
- **No PLC writes** anywhere in v1.
- **RAG** is search/explanation/audit only. Not numeric training data.

## Code Rules
- Do not hardcode system-specific constants (Kt, rated current, temp limits, etc.). Use `system_parameters.yaml`.
- Do not hardcode PLC tag names. Use `plc_tag_mapping.yaml`.
- Do not commit generated data, SQLite DBs, model binaries, artifacts, caches, or vector indexes.
- Do not implement anything outside the current task scope.

## Documentation Rules
- Read workflow memory files before starting any task.
- Update workflow memory files after completing any task.
- Always append history. Never erase old entries.
- Mark unknown values `[TBD]` and record in `OPEN_QUESTIONS.md`.

## Safety Rules
- Any advisory output must include: `mode=advisory_only`, `human_approval_required=true`, `autonomous_action=false`, `plc_write_allowed=false`, `plc_write_performed=false`.
- `write_register`, `write_registers`, `write_coil`, `write_coils` are forbidden in v1.
- Invalid artifact checksum must fail closed.
- RAG cannot override safety gates.

## Workflow Rules
- If docs/repo mismatch found: stop, report in `REPO_REALITY_CHECK.md`, then proceed.
- If a command fails: record in `ERROR_LOG.md`.
- If a design decision is made: record in `DECISION_LOG.md`.
- If a safety-relevant change is made: record in `SAFETY_AUDIT_LOG.md`.
