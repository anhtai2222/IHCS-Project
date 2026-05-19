#!/bin/bash
# Phase 1 Docker entrypoint — dev/smoke-test only
set -e

echo "[IHCS Phase 1] Starting..."
echo "[IHCS Phase 1] SAFETY: advisory-only, no PLC writes"
echo "[IHCS Phase 1] Command: $@"

exec "$@"
