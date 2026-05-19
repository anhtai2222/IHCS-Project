# docker/ — IHCS Docker Dev/Smoke-Test Environment

Docker is used for reproducible Phase 1 development and smoke tests only.

## Scope
Docker is for:
- Phase 1 training pipeline development
- SQLite schema tests
- CSV ingestion smoke tests
- Preprocessing tests
- LSTM/PPO smoke tests
- Artifact validation
- Phase 2 advisory smoke tests

Docker is NOT for:
- Real PLC communication
- PLC writes
- Production deployment automation
- Full heavy model training in CI
- Hiding Raspberry Pi hardware-specific issues

## Images
| Image | Dockerfile | Purpose |
|-------|-----------|---------|
| `ihcs-phase1` | `Dockerfile.phase1` | Phase 1 training pipeline |
| `ihcs-phase2` | `Dockerfile.phase2` | Phase 2 advisory smoke test |

## Quick Start
```bash
# Build Phase 1
docker compose -f docker/compose.yaml build phase1

# Run Phase 1 tests
docker compose -f docker/compose.yaml run --rm phase1 python -m pytest Phase_1_PC_Training/tests

# Run Phase 2 smoke test
docker compose -f docker/compose.yaml run --rm phase2 \
  python -m Phase_2_RaspberryPi_Deployment.scripts.run_advisory_smoke
```

## Requirements Files
| File | Contents |
|------|---------|
| `requirements/phase1.txt` | Core Phase 1 dependencies |
| `requirements/phase2.txt` | Phase 2 runtime dependencies |
| `requirements/rl.txt` | RL/PPO training dependencies |
| `requirements/rag.txt` | RAG/embedding dependencies |
| `requirements/dev.txt` | Development/test tools |
