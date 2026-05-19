# 005-sqlite-historian-schema.md — SQLite Historian Schema

## Goal
Implement the SQLite historian schema and a script to create a clean database.

## Status
PENDING

## Prerequisites
- Task 004 completed (signal registry and system parameters defined).

## Instructions
1. Read `shared/contracts/historian_contract.md` for the full schema.
2. Implement `Phase_1_PC_Training/db/create_historian.py`:
   - Create all required tables.
   - Insert canonical signals from signal registry.
   - Insert system parameters from `system_parameters.yaml`.
   - Insert derived signal definitions.
3. Write a test in `Phase_1_PC_Training/tests/test_historian_schema.py`.
4. Verify `python -m Phase_1_PC_Training.db.create_historian --db /tmp/test_ihcs.sqlite` works.
5. Update `docs/workflow/TASK_HISTORY.md`.

## Output Files
```
Phase_1_PC_Training/db/create_historian.py
Phase_1_PC_Training/db/__init__.py
Phase_1_PC_Training/tests/test_historian_schema.py
```

## Command to Test
```bash
python -m Phase_1_PC_Training.db.create_historian \
  --db Phase_1_PC_Training/data/historian/ihcs.sqlite
```

## Acceptance Criteria
- [ ] All required tables exist after running create script.
- [ ] Clean DB can be created from scratch.
- [ ] Schema supports measured and derived signals.
- [ ] `signals` table has all canonical signals.
- [ ] `system_parameters` table has all configurable params.
- [ ] Tests pass.
- [ ] SQLite DB file is NOT committed (in .gitignore).
