"""
Phase 2 safety checks for advisory output.

Verifies all mandatory safety invariants are present and correct
before the advisory JSON is presented to the operator.
Raises SafetyViolationError if any invariant is violated.
"""


class SafetyViolationError(Exception):
    pass


_REQUIRED = {
    "mode": "advisory_only",
    ("safety", "human_approval_required"): True,
    ("safety", "autonomous_action"): False,
    ("safety", "plc_write_allowed"): False,
    ("safety", "plc_write_performed"): False,
    "operator_action_required": True,
}


def verify_advisory(advisory: dict) -> None:
    """
    Check all mandatory safety invariants in an advisory dict.
    Raises SafetyViolationError on the first violation found.
    """
    violations = []
    safety = advisory.get("safety", {})

    if advisory.get("mode") != "advisory_only":
        violations.append(f"mode must be 'advisory_only', got {advisory.get('mode')!r}")
    if advisory.get("operator_action_required") is not True:
        violations.append("operator_action_required must be True")
    if safety.get("human_approval_required") is not True:
        violations.append("safety.human_approval_required must be True")
    if safety.get("autonomous_action") is not False:
        violations.append("safety.autonomous_action must be False")
    if safety.get("plc_write_allowed") is not False:
        violations.append("safety.plc_write_allowed must be False")
    if safety.get("plc_write_performed") is not False:
        violations.append("safety.plc_write_performed must be False")

    if violations:
        raise SafetyViolationError(
            "Advisory safety invariant violations:\n" + "\n".join(f"  - {v}" for v in violations)
        )


def is_safe(advisory: dict) -> bool:
    """Return True if all safety invariants hold, False otherwise."""
    try:
        verify_advisory(advisory)
        return True
    except SafetyViolationError:
        return False


if __name__ == "__main__":
    import json
    import sys
    data = json.loads(sys.stdin.read())
    try:
        verify_advisory(data)
        print("Safety check PASSED")
        sys.exit(0)
    except SafetyViolationError as e:
        print(f"Safety check FAILED:\n{e}")
        sys.exit(1)
