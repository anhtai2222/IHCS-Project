# Phase_2_RaspberryPi_Deployment/ — IHCS Phase 2 Advisory Runtime

Runs on Raspberry Pi. Loads artifact, runs inference, produces advisory-only recommendations.

## Safety
- Phase 2 v1 is advisory-only. No autonomous actuation. No PLC writes.
- Human approval is mandatory before any real control action.
- Advisory output always includes: `mode=advisory_only`, `human_approval_required=true`, `plc_write_allowed=false`.
- See `shared/safety/` for the full safety contract.

## Directory Structure
```
Phase_2_RaspberryPi_Deployment/
├── models/     # Deployed artifact packages (gitignored — copy from Phase 1 artifacts)
├── runtime/    # Artifact loader, inference engine, safety envelope
├── safety/     # Phase 2 safety checks
├── hmi/        # Operator interface (CLI/API/dashboard — TBD)
├── rag/        # Optional RAG context retrieval
├── scripts/    # verify_artifact, run_advisory_smoke, verify_no_plc_writes
└── tests/      # Advisory runtime tests
```

## Status
Skeleton only. Implementation in `.tasks/014-phase2-advisory-runtime.md`.

## Deployment
See `docs/technical/DEPLOYMENT.md` for deployment steps.
See `docs/workflow/RUNBOOK.md` for command reference.

## Safety Verification
```bash
grep -R "write_register\|write_coil" shared Phase_2_RaspberryPi_Deployment || true
```
Expected: no matches in v1.
