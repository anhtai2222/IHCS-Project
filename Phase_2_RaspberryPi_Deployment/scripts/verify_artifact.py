"""
Verify artifact integrity before deploying to Raspberry Pi.

Usage: python verify_artifact.py <artifact_dir>

Exits 0 on success, 1 on failure.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from Phase_2_RaspberryPi_Deployment.runtime.artifact_loader import (
    ArtifactIntegrityError,
    ArtifactLoader,
)


def verify(artifact_dir: str) -> bool:
    loader = ArtifactLoader(artifact_dir)
    try:
        manifest = loader.load_and_verify()
        print(f"[OK] Artifact loaded: {manifest['artifact_name']} v{manifest['artifact_version']}")
        print(f"[OK] safety_mode = {manifest['safety_mode']}")
        print(f"[OK] plc_write_allowed = {manifest['plc_write_allowed']}")
        print(f"[OK] human_approval_required = {manifest['human_approval_required']}")
        print(f"[OK] Checksums verified for all files")
        return True
    except ArtifactIntegrityError as e:
        print(f"[FAIL] Artifact integrity error:\n{e}", file=sys.stderr)
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} <artifact_dir>", file=sys.stderr)
        sys.exit(1)
    ok = verify(sys.argv[1])
    sys.exit(0 if ok else 1)
