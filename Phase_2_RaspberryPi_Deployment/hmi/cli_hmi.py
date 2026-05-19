"""
Phase 2 CLI operator interface (HMI).

Displays advisory output in a human-readable format and prompts the operator
to approve or reject the recommendation before any action is taken.

Safety contract: this module NEVER initiates control actions.
It only formats output and records operator decisions.
All decisions are logged to an audit trail.
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def format_advisory(advisory: dict) -> str:
    ts = advisory.get("timestamp_utc", "?")
    mode = advisory.get("mode", "?")
    rec = advisory.get("recommendation", {})
    safety = advisory.get("safety", {})
    state = advisory.get("current_state", {})
    anomaly = advisory.get("model_evidence", {}).get("lstm_anomaly_score")
    envelope = safety.get("safety_envelope", "?")

    lines = [
        "=" * 60,
        f"IHCS ADVISORY — {ts}",
        f"Mode: {mode}  |  Safety envelope: {envelope}",
        "-" * 60,
        "Current state:",
    ]
    for k, v in state.items():
        if v is not None:
            lines.append(f"  {k}: {v}")
    lines.append("-" * 60)

    rec_type = rec.get("type", "?")
    lines.append(f"Recommendation ({rec_type}):")

    if rec.get("block_reason"):
        lines.append(f"  BLOCKED: {rec['block_reason']}")
    else:
        delta = rec.get("recommended_delta_setpoint_rpm")
        setpoint = rec.get("recommended_setpoint_rpm")
        confidence = rec.get("confidence")
        lines.append(f"  delta setpoint: {delta} RPM")
        lines.append(f"  recommended setpoint: {setpoint} RPM")
        lines.append(f"  confidence: {confidence}")

    if anomaly is not None:
        lines.append(f"Anomaly score: {anomaly:.6f}")

    lines.append("-" * 60)
    lines.append(f"human_approval_required: {safety.get('human_approval_required')}")
    lines.append(f"autonomous_action:        {safety.get('autonomous_action')}")
    lines.append(f"plc_write_allowed:        {safety.get('plc_write_allowed')}")
    lines.append("=" * 60)
    return "\n".join(lines)


def prompt_operator(advisory: dict, auto_reject: bool = False) -> dict:
    """
    Display the advisory and prompt for operator approval.

    Returns a decision dict:
      {approved: bool, timestamp_utc: str, operator_input: str, advisory_ts: str}

    With auto_reject=True (non-interactive / test mode), always rejects.
    """
    print(format_advisory(advisory))

    if auto_reject or not sys.stdin.isatty():
        decision_input = "n"
        print("[non-interactive] auto-rejecting advisory")
    else:
        try:
            decision_input = input("Approve recommendation? [y/N]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            decision_input = "n"
            print("\nAborted — rejecting advisory")

    approved = decision_input in ("y", "yes")
    decision = {
        "approved": approved,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "operator_input": decision_input,
        "advisory_timestamp_utc": advisory.get("timestamp_utc"),
        "recommendation": advisory.get("recommendation", {}),
    }
    print(f"Decision: {'APPROVED' if approved else 'REJECTED'}")
    return decision


def log_decision(decision: dict, log_path: str) -> None:
    """Append decision to JSONL audit log."""
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a") as f:
        f.write(json.dumps(decision) + "\n")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="IHCS CLI operator HMI")
    parser.add_argument("advisory_json", nargs="?", help="Path to advisory JSON file (stdin if omitted)")
    parser.add_argument("--log", default="logs/operator_decisions.jsonl")
    parser.add_argument("--auto-reject", action="store_true", help="Non-interactive: always reject")
    args = parser.parse_args()

    if args.advisory_json:
        advisory = json.loads(Path(args.advisory_json).read_text())
    else:
        advisory = json.loads(sys.stdin.read())

    from Phase_2_RaspberryPi_Deployment.safety.safety_checks import verify_advisory, SafetyViolationError
    try:
        verify_advisory(advisory)
    except SafetyViolationError as e:
        print(f"SAFETY VIOLATION — refusing to display advisory:\n{e}", file=sys.stderr)
        sys.exit(2)

    decision = prompt_operator(advisory, auto_reject=args.auto_reject)
    log_decision(decision, args.log)
