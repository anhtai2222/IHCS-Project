"""Tests for Phase 2 safety_checks and cli_hmi modules."""

import io
import json
import pytest


def _valid_advisory():
    return {
        "timestamp_utc": "2026-01-01T00:00:00+00:00",
        "mode": "advisory_only",
        "system_id": "ihcs_servo_conveyor",
        "current_state": {"setpoint_rpm": 1500.0, "speed_rpm": 1490.0},
        "recommendation": {
            "type": "command_setpoint_recommendation",
            "recommended_delta_setpoint_rpm": 5.0,
            "recommended_setpoint_rpm": 1505.0,
            "confidence": 0.8,
        },
        "model_evidence": {},
        "safety": {
            "safety_envelope": "pass",
            "human_approval_required": True,
            "autonomous_action": False,
            "plc_write_performed": False,
            "plc_write_allowed": False,
        },
        "rag_context": {"status": "unavailable", "sources": []},
        "operator_action_required": True,
    }


# --- safety_checks ---

class TestSafetyChecks:
    def test_valid_advisory_passes(self):
        from Phase_2_RaspberryPi_Deployment.safety.safety_checks import verify_advisory
        verify_advisory(_valid_advisory())  # should not raise

    def test_is_safe_true_for_valid(self):
        from Phase_2_RaspberryPi_Deployment.safety.safety_checks import is_safe
        assert is_safe(_valid_advisory()) is True

    def test_wrong_mode_raises(self):
        from Phase_2_RaspberryPi_Deployment.safety.safety_checks import verify_advisory, SafetyViolationError
        adv = _valid_advisory()
        adv["mode"] = "autonomous"
        with pytest.raises(SafetyViolationError, match="mode"):
            verify_advisory(adv)

    def test_plc_write_allowed_true_raises(self):
        from Phase_2_RaspberryPi_Deployment.safety.safety_checks import verify_advisory, SafetyViolationError
        adv = _valid_advisory()
        adv["safety"]["plc_write_allowed"] = True
        with pytest.raises(SafetyViolationError, match="plc_write_allowed"):
            verify_advisory(adv)

    def test_autonomous_action_true_raises(self):
        from Phase_2_RaspberryPi_Deployment.safety.safety_checks import verify_advisory, SafetyViolationError
        adv = _valid_advisory()
        adv["safety"]["autonomous_action"] = True
        with pytest.raises(SafetyViolationError, match="autonomous_action"):
            verify_advisory(adv)

    def test_human_approval_false_raises(self):
        from Phase_2_RaspberryPi_Deployment.safety.safety_checks import verify_advisory, SafetyViolationError
        adv = _valid_advisory()
        adv["safety"]["human_approval_required"] = False
        with pytest.raises(SafetyViolationError, match="human_approval_required"):
            verify_advisory(adv)

    def test_operator_action_required_false_raises(self):
        from Phase_2_RaspberryPi_Deployment.safety.safety_checks import verify_advisory, SafetyViolationError
        adv = _valid_advisory()
        adv["operator_action_required"] = False
        with pytest.raises(SafetyViolationError, match="operator_action_required"):
            verify_advisory(adv)

    def test_is_safe_false_for_violated(self):
        from Phase_2_RaspberryPi_Deployment.safety.safety_checks import is_safe
        adv = _valid_advisory()
        adv["mode"] = "autonomous"
        assert is_safe(adv) is False


# --- cli_hmi ---

class TestCliHmi:
    def test_format_advisory_contains_mode(self):
        from Phase_2_RaspberryPi_Deployment.hmi.cli_hmi import format_advisory
        output = format_advisory(_valid_advisory())
        assert "advisory_only" in output

    def test_format_advisory_contains_recommendation(self):
        from Phase_2_RaspberryPi_Deployment.hmi.cli_hmi import format_advisory
        output = format_advisory(_valid_advisory())
        assert "1505" in output  # recommended setpoint

    def test_prompt_auto_reject_returns_rejected(self):
        from Phase_2_RaspberryPi_Deployment.hmi.cli_hmi import prompt_operator
        decision = prompt_operator(_valid_advisory(), auto_reject=True)
        assert decision["approved"] is False

    def test_prompt_decision_has_required_keys(self):
        from Phase_2_RaspberryPi_Deployment.hmi.cli_hmi import prompt_operator
        decision = prompt_operator(_valid_advisory(), auto_reject=True)
        assert "approved" in decision
        assert "timestamp_utc" in decision
        assert "advisory_timestamp_utc" in decision

    def test_log_decision_writes_jsonl(self, tmp_path):
        from Phase_2_RaspberryPi_Deployment.hmi.cli_hmi import log_decision
        log_path = str(tmp_path / "decisions.jsonl")
        decision = {"approved": False, "timestamp_utc": "2026-01-01T00:00:00+00:00"}
        log_decision(decision, log_path)
        lines = (tmp_path / "decisions.jsonl").read_text().strip().splitlines()
        assert len(lines) == 1
        assert json.loads(lines[0])["approved"] is False


# --- rag_context ---

class TestRagContext:
    def test_provider_unavailable_when_no_index(self, tmp_path):
        from Phase_2_RaspberryPi_Deployment.rag.rag_context import RagContextProvider
        provider = RagContextProvider(str(tmp_path / "nonexistent"))
        ok = provider.load()
        assert ok is False
        assert provider.available is False

    def test_get_rag_context_returns_unavailable_when_not_loaded(self, tmp_path):
        from Phase_2_RaspberryPi_Deployment.rag.rag_context import RagContextProvider
        provider = RagContextProvider(str(tmp_path / "nonexistent"))
        provider.load()
        ctx = provider.get_rag_context("motor anomaly")
        assert ctx["status"] == "unavailable"
        assert ctx["sources"] == []
