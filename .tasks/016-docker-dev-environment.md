# 016-docker-dev-environment.md — Docker Dev Environment

## Goal
Verify and finalize the Docker development/smoke-test environment.

## Status
PENDING (skeleton created in Stage 0)

## Instructions
1. Read `docs/workflow/DOCKER_NOTES.md`.
2. Verify `docker/Dockerfile.phase1` builds successfully:
   ```bash
   docker compose -f docker/compose.yaml build phase1
   ```
3. Run Phase 1 tests inside Docker:
   ```bash
   docker compose -f docker/compose.yaml run --rm phase1 python -m pytest Phase_1_PC_Training/tests
   ```
4. If Phase 2 Docker image is desired, verify `docker/Dockerfile.phase2` builds.
5. Verify generated data/model files are excluded from Docker build context.
6. Document any platform-specific issues in `DOCKER_NOTES.md`.
7. Update `docs/workflow/DOCKER_NOTES.md` with results.

## Acceptance Criteria
- [ ] Phase 1 Docker image builds.
- [ ] Phase 1 tests pass inside Docker.
- [ ] Phase 2 Docker image builds (or marked as optional with reason).
- [ ] Generated data/models excluded from build context.
- [ ] Docker commands documented in `RUNBOOK.md`.
- [ ] Docker is dev/smoke-test only (not production control).

## Notes
Docker is NOT for: real PLC communication, PLC writes, production deployment.
Docker images must not contain model binaries, SQLite DBs, or generated data.
