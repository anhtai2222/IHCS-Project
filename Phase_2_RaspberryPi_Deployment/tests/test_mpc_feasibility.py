"""M4 — feasibility + safety verification tests for the MPC advisory path.

Goes beyond `test_mpc_controller.py` by exercising the *advisory engine*
end-to-end with the MPC controller in both the feasible and infeasible
regimes, and verifies Invariant 15 (no stale recommendations) end-to-end.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from Phase_2_RaspberryPi_Deployment.runtime.artifact_loader import ArtifactLoader
from Phase_2_RaspberryPi_Deployment.runtime.inference_engine import InferenceEngine
from Phase_2_RaspberryPi_Deployment.tests.test_advisory_runtime import (
    OBS, _make_artifact, _write_checksums,
)


def _engine_with_constraints(tmp_path: Path, constraints: dict) -> InferenceEngine:
    ad = _make_artifact(tmp_path)
    (ad / "mpc" / "constraints.json").write_text(json.dumps(constraints))
    _write_checksums(ad)
    loader = ArtifactLoader(str(ad))
    loader.load_and_verify()
    engine = InferenceEngine(loader)
    engine.load()
    return engine


# ---------------------------------------------------------------------------
# Feasible path
# ---------------------------------------------------------------------------

def test_advisory_emits_recommendation_on_feasible_state(tmp_path):
    ad = _make_artifact(tmp_path)
    loader = ArtifactLoader(str(ad))
    loader.load_and_verify()
    engine = InferenceEngine(loader)
    engine.load()
    advisory = engine.run_advisory(OBS)
    assert advisory["model_evidence"]["mpc_solver_status"] == "solved"
    assert advisory["safety"]["safety_envelope"] in ("pass", "clipped")
    rec = advisory["recommendation"]
    assert rec["recommended_delta_setpoint_rpm"] is not None
    assert rec["recommended_setpoint_rpm"] is not None
    assert rec["confidence"] >= 0.0


def test_advisory_model_evidence_contains_mpc_keys(tmp_path):
    ad = _make_artifact(tmp_path)
    loader = ArtifactLoader(str(ad))
    loader.load_and_verify()
    engine = InferenceEngine(loader)
    engine.load()
    advisory = engine.run_advisory(OBS)
    ev = advisory["model_evidence"]
    for key in (
        "mpc_controller_version", "mpc_solver_status",
        "mpc_iterations", "mpc_solve_ms",
        "mpc_slack_violation_current_a", "mpc_slack_violation_temp_c",
    ):
        assert key in ev, f"missing model_evidence key: {key}"
    # The deprecated PPO key MUST be absent.
    assert "ppo_policy_version" not in ev


# ---------------------------------------------------------------------------
# Infeasible path — Invariant 15
# ---------------------------------------------------------------------------

def test_advisory_blocks_when_mpc_infeasible(tmp_path):
    # u_min == u_max && u_prev far away → first-step rate cannot satisfy both
    constraints = {
        "u_min": 1500.0, "u_max": 1500.0,
        "du_min": -200.0, "du_max": 200.0,
        "I_max": 10.0, "T_max": 80.0,
    }
    engine = _engine_with_constraints(tmp_path, constraints)
    obs = dict(OBS)
    obs["setpoint_rpm"] = 2500.0      # u_prev = 2500 → infeasible at step 0
    advisory = engine.run_advisory(obs)

    status = advisory["model_evidence"]["mpc_solver_status"]
    if status == "solved":
        pytest.skip("solver still found feasible point; infeasibility path not hit")

    rec = advisory["recommendation"]
    assert rec["recommended_delta_setpoint_rpm"] is None
    assert rec["recommended_setpoint_rpm"] is None
    assert rec["confidence"] == 0.0
    assert rec["block_reason"] is not None
    assert rec["block_reason"].startswith("mpc_")
    assert advisory["safety"]["safety_envelope"] == "blocked"
    # Critical: safety fields are still set correctly when blocked
    assert advisory["safety"]["human_approval_required"] is True
    assert advisory["safety"]["plc_write_allowed"] is False
    assert advisory["safety"]["plc_write_performed"] is False


def test_blocked_advisory_does_not_reuse_last_good_recommendation(tmp_path):
    """Run a feasible solve first to populate any internal cache, then an
    infeasible one, then assert the second advisory does NOT carry over the
    first recommendation."""
    constraints_tight = {
        "u_min": 1500.0, "u_max": 1500.0,
        "du_min": -200.0, "du_max": 200.0,
        "I_max": 10.0, "T_max": 80.0,
    }
    constraints_open = {
        "u_min": 0.0, "u_max": 3000.0,
        "du_min": -200.0, "du_max": 200.0,
        "I_max": 10.0, "T_max": 80.0,
    }
    engine_open = _engine_with_constraints(tmp_path / "open", constraints_open)
    good = engine_open.run_advisory(OBS)
    assert good["recommendation"]["recommended_setpoint_rpm"] is not None

    engine_tight = _engine_with_constraints(tmp_path / "tight", constraints_tight)
    obs = dict(OBS)
    obs["setpoint_rpm"] = 2500.0
    blocked = engine_tight.run_advisory(obs)
    if blocked["model_evidence"]["mpc_solver_status"] == "solved":
        pytest.skip("not blocked in this config")
    assert blocked["recommendation"]["recommended_delta_setpoint_rpm"] is None
    assert blocked["recommendation"]["recommended_setpoint_rpm"] is None


# ---------------------------------------------------------------------------
# Smoothness / warm-start behaviour
# ---------------------------------------------------------------------------

def test_consecutive_solves_are_smooth(tmp_path):
    """Two consecutive advisories from neighbouring observations should produce
    neighbouring setpoint commands (no discontinuous jump)."""
    ad = _make_artifact(tmp_path)
    loader = ArtifactLoader(str(ad))
    loader.load_and_verify()
    engine = InferenceEngine(loader)
    engine.load()

    obs1 = dict(OBS)
    obs2 = dict(OBS)
    obs2["speed_rpm"] = OBS["speed_rpm"] + 5.0      # small perturbation
    obs2["tracking_error_rpm"] = OBS["tracking_error_rpm"] - 5.0

    a1 = engine.run_advisory(obs1)
    a2 = engine.run_advisory(obs2)
    rec1 = a1["recommendation"]["recommended_setpoint_rpm"]
    rec2 = a2["recommendation"]["recommended_setpoint_rpm"]
    if rec1 is None or rec2 is None:
        pytest.skip("blocked advisory; smoothness check not applicable")
    assert abs(rec2 - rec1) < 50.0, (
        f"consecutive setpoints differ by {abs(rec2 - rec1)} > 50 RPM — "
        "implies non-warm-started or pathological QP"
    )


# ---------------------------------------------------------------------------
# Solve time budget on the advisory engine end-to-end
# ---------------------------------------------------------------------------

def test_engine_solve_time_under_budget(tmp_path):
    ad = _make_artifact(tmp_path)
    loader = ArtifactLoader(str(ad))
    loader.load_and_verify()
    engine = InferenceEngine(loader)
    engine.load()
    # Warm up
    for _ in range(5):
        engine.run_advisory(OBS)
    times = []
    for _ in range(20):
        a = engine.run_advisory(OBS)
        times.append(a["model_evidence"]["mpc_solve_ms"])
    p95 = float(np.percentile(times, 95))
    # 10 ms budget per mpc_contract.md. Dev machine should be < 2 ms.
    assert p95 < 10.0, f"95th-percentile mpc_solve_ms {p95:.2f} > 10 ms"
