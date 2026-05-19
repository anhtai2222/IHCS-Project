# 002-repo-reality-check.md — Repository Reality Check

## Goal
Inspect repo and compare with expected structure in `PROJECT_MASTER_PROMPT.md` Section 3.
Do NOT implement anything. Only report.

## Status
PENDING

## Instructions
1. List all existing directories and files (non-gitignored).
2. Compare against target structure.
3. Document mismatches in `docs/technical/REPO_REALITY_CHECK.md`.
4. Document any safety risks (unexpected PLC write code, etc.).
5. Update `docs/workflow/ERROR_LOG.md` if mismatches found.
6. Update `docs/workflow/PROJECT_STATE.md` with reality check results.

## Output Files
```
docs/technical/REPO_REALITY_CHECK.md  (update with findings)
docs/workflow/ERROR_LOG.md            (if mismatches)
docs/workflow/PROJECT_STATE.md        (update current state)
```

## Acceptance Criteria
- [ ] Existing folders listed.
- [ ] Missing folders listed.
- [ ] All mismatches documented.
- [ ] Safety risks documented.
- [ ] No runtime code written.

## Notes
Run this before starting any implementation task.
