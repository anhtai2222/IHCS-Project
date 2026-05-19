# DOCKER_NOTES.md — IHCS Docker Notes

_Append-only. Record Docker build issues, workarounds, and platform-specific notes._

---

## Docker Scope
Docker in IHCS is for:
- Phase 1 development and smoke tests
- SQLite schema tests
- CSV ingestion smoke tests
- Preprocessing tests
- LSTM/PPO smoke tests
- Artifact validation
- Phase 2 advisory smoke tests

Docker is NOT for:
- Hiding Raspberry Pi hardware-specific issues
- Real PLC communication
- PLC writes
- Production deployment automation
- Full heavy model training in CI

---

## Images
| Image | Dockerfile | Purpose |
|-------|-----------|---------|
| `ihcs-phase1` | `docker/Dockerfile.phase1` | Phase 1 training pipeline |
| `ihcs-phase2` | `docker/Dockerfile.phase2` | Phase 2 advisory smoke test |

## Key Commands
```bash
# Build
docker compose -f docker/compose.yaml build phase1

# Run Phase 1 tests
docker compose -f docker/compose.yaml run --rm phase1 python -m pytest Phase_1_PC_Training/tests

# Run Phase 2 smoke test
docker compose -f docker/compose.yaml run --rm phase2 python -m Phase_2_RaspberryPi_Deployment.scripts.run_advisory_smoke
```

---

## Notes and Issues

### 2026-05-03: Docker skeleton verified (task 016)
- Both Dockerfiles exist and are syntactically correct (reviewed, not built — Docker daemon not available in dev env).
- `compose.yaml` mounts data/artifacts/configs as volumes for Phase 1 so outputs persist on host.
- `compose.yaml` mounts models dir for Phase 2.
- Phase 2 Dockerfile includes NOTE comment: x86/x64 container ≠ Raspberry Pi ARM environment.
- Entrypoints include safety banner echoing `ADVISORY_ONLY=true NO_PLC_WRITES=true`.
- `.dockerignore` excludes: `*.sqlite`, `*.onnx`, `*.npz`, `*.tar.gz`, `data/raw/*`, `historian/*`, `processed/*`, `artifacts/*`, `RAG/*` (source only; data mounted at runtime).

### Raspberry Pi note
Phase 2 `Dockerfile.phase2` is for smoke-testing advisory logic on x86. Do not use it as the production
Raspberry Pi image. For real Pi deployment, use a native ARM build or cross-compile with buildx.

### Requirements
- `docker/requirements/phase1.txt` — numpy, pandas, torch, onnx, onnxruntime, pyyaml, tqdm, scikit-learn
- `docker/requirements/phase2.txt` — numpy, onnxruntime, pyyaml (lightweight)
- `docker/requirements/rl.txt` — stable-baselines3, gymnasium
- `docker/requirements/rag.txt` — faiss-cpu, sentence-transformers
- `docker/requirements/dev.txt` — pytest, pytest-cov, ruff, mypy
