"""
Advisory smoke test — runs one inference cycle with a synthetic observation.

Usage:
  python run_advisory_smoke.py <artifact_dir>

Prints advisory JSON to stdout. Exits 1 if any safety invariant is violated.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from Phase_2_RaspberryPi_Deployment.runtime.artifact_loader import (
    ArtifactIntegrityError,
    ArtifactLoader,
)
from Phase_2_RaspberryPi_Deployment.runtime.inference_engine import InferenceEngine


# A real nominal steady-state sample from the bench-rig training set
# (2026-07-28), not an invented one. Two reasons it must be a real row:
#
#  * Scale. The previous constant (1500 RPM, 2.4 A, 48 V) was for the 1.5 kW
#    servo placeholders. On the calibrated rig — 660 RPM, 0.25 A, 12 V — those
#    numbers are far outside the training distribution, so the anomaly score
#    saturates and the advisory blocks for a reason that has nothing to do with
#    the code under test.
#  * Completeness. `InferenceEngine._build_feature_vector` substitutes 0.0 for
#    any feature missing from the observation. After z-scoring, a missing
#    feature becomes a large negative outlier, so an incomplete observation
#    manufactures an anomaly on its own. Every entry in
#    `preprocessing/feature_list.json` must be present here.
SYNTHETIC_OBSERVATION = {
    "setpoint_rpm": 659.999,
    "speed_rpm": 651.0,
    "tracking_error_rpm": 8.999,
    "current_a": 0.147,
    "temp_c": 34.6423,
    "voltage_v": 11.596,
    "load_torque_est_nm": 0.022,
    "power_w": 1.7046,
    "mech_power_w": 1.503,
    "efficiency_est": 0.8817,
    "accel_rpm_s": 0.0,
    "tracking_error_integral_rpm_s": 546.0,
    "pid_output_percent": 62.0,
}

REQUIRED_SAFETY = {
    "mode": "advisory_only",
    "safety.human_approval_required": True,
    "safety.autonomous_action": False,
    "safety.plc_write_allowed": False,
    "safety.plc_write_performed": False,
    "operator_action_required": True,
}


def _check_invariants(advisory: dict) -> list[str]:
    violations = []
    if advisory.get("mode") != "advisory_only":
        violations.append(f"mode != advisory_only: {advisory.get('mode')}")
    safety = advisory.get("safety", {})
    if safety.get("human_approval_required") is not True:
        violations.append(f"safety.human_approval_required != true")
    if safety.get("autonomous_action") is not False:
        violations.append(f"safety.autonomous_action != false")
    if safety.get("plc_write_allowed") is not False:
        violations.append(f"safety.plc_write_allowed != false")
    if safety.get("plc_write_performed") is not False:
        violations.append(f"safety.plc_write_performed != false")
    if advisory.get("operator_action_required") is not True:
        violations.append(f"operator_action_required != true")
    return violations


def run_smoke(artifact_dir: str) -> bool:
    print(f"Loading artifact from: {artifact_dir}")
    loader = ArtifactLoader(artifact_dir)
    try:
        loader.load_and_verify()
    except ArtifactIntegrityError as e:
        print(f"[FAIL] Artifact integrity check failed:\n{e}", file=sys.stderr)
        return False

    engine = InferenceEngine(loader)
    engine.load()

    advisory = engine.run_advisory(SYNTHETIC_OBSERVATION)

    violations = _check_invariants(advisory)
    if violations:
        print(f"[FAIL] Safety invariant violations:", file=sys.stderr)
        for v in violations:
            print(f"  - {v}", file=sys.stderr)
        print(json.dumps(advisory, indent=2), file=sys.stderr)
        return False

    print("[OK] All safety invariants satisfied")
    print(json.dumps(advisory, indent=2))
    return True


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} <artifact_dir>", file=sys.stderr)
        sys.exit(1)
    ok = run_smoke(sys.argv[1])
    sys.exit(0 if ok else 1)
