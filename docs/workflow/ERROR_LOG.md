# ERROR_LOG.md — IHCS Errors, Failures, and Mismatches

_Append-only. Add new entries at the bottom._

---

## Entry Template
```
### [YYYY-MM-DD] Error Title
- **Stage/Task**: Which task this occurred in.
- **Command/Action**: What was attempted.
- **Error**: What failed.
- **Resolution**: How it was resolved (or OPEN if unresolved).
- **Impact**: What was affected.
```

---

## Known Risks (pre-implementation)

### [2026-05-03] Repo/docs mismatch risk at project start
- **Stage/Task**: Stage 0 — Setup
- **Command/Action**: N/A (risk identified proactively)
- **Error**: The repo is new; all source files are stubs. No implementation exists yet. Any agent that reads this log before repo reality check should not assume any module is implemented.
- **Resolution**: Run `002-repo-reality-check` before implementing any runtime logic.
- **Impact**: All module paths listed in `README.md` and `PRD.md` are targets, not yet implemented.

---

### [2026-05-03] derive_signals not idempotent
- **Stage/Task**: Task 007
- **Command/Action**: Calling `derive_signals()` twice on same run_id
- **Error**: Inserts duplicate derived-signal rows (no primary key constraint on timeseries_samples prevents this).
- **Resolution**: Documented in test (test_idempotent_derivation). Callers must not call derive_signals twice on same run. Future fix: add a check before insert or add a unique constraint.
- **Impact**: Double-calling creates duplicate derived rows; downstream stats will be skewed.

### [2026-05-03] Torque estimation silently skipped if Kt=[TBD]
- **Stage/Task**: Task 007
- **Command/Action**: Running derive_signals with Kt=[TBD] in system_parameters
- **Error**: `_float("Kt")` returns `None` when value is "[TBD]", so torque estimation block is skipped silently.
- **Resolution**: Documented; acceptable for skeleton phase. Must be addressed before real training.
- **Impact**: `load_torque_est_nm` will not be generated until Kt is set.

---

## New Entries
_Add below_
