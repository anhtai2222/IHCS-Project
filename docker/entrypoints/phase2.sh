#!/bin/bash
# Phase 2 Docker entrypoint — smoke-test only (NOT production Raspberry Pi)
set -e

echo "[IHCS Phase 2] Starting (SMOKE TEST MODE — not Raspberry Pi runtime)..."
echo "[IHCS Phase 2] SAFETY: advisory-only, no PLC writes, human approval required"
echo "[IHCS Phase 2] Command: $@"

exec "$@"
