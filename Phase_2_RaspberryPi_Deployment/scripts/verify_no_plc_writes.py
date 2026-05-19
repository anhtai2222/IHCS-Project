"""
Static verification that Phase 2 runtime contains no PLC write operations.

Searches Python source files for forbidden patterns.
Exits 0 if clean, 1 if violations found.

Usage: python verify_no_plc_writes.py [search_root]
"""

import re
import sys
from pathlib import Path

FORBIDDEN_PATTERNS = [
    (re.compile(r"plc_write_allowed\s*=\s*True", re.IGNORECASE), "plc_write_allowed=True"),
    (re.compile(r"plc_write_performed\s*=\s*True", re.IGNORECASE), "plc_write_performed=True"),
    (re.compile(r"autonomous_action\s*=\s*True", re.IGNORECASE), "autonomous_action=True"),
    (re.compile(r"human_approval_required\s*=\s*False", re.IGNORECASE), "human_approval_required=False"),
    (re.compile(r"write_register\s*\(", re.IGNORECASE), "write_register() call"),
    (re.compile(r"plc\.write\b", re.IGNORECASE), "plc.write call"),
    (re.compile(r"modbus.*write", re.IGNORECASE), "modbus write"),
    (re.compile(r"operator_action_required\s*=\s*False", re.IGNORECASE), "operator_action_required=False"),
]

EXCLUDE_DIRS = {"__pycache__", ".git", "node_modules", ".venv", "venv", "tests"}


def scan(root: str) -> list[tuple[str, int, str, str]]:
    violations = []
    for py_file in Path(root).rglob("*.py"):
        if any(part in EXCLUDE_DIRS for part in py_file.parts):
            continue
        # Skip this script and test files that deliberately reference these strings
        if py_file.name in ("verify_no_plc_writes.py",):
            continue
        try:
            lines = py_file.read_text(errors="replace").splitlines()
        except Exception:
            continue
        for lineno, line in enumerate(lines, 1):
            for pattern, label in FORBIDDEN_PATTERNS:
                if pattern.search(line):
                    violations.append((str(py_file), lineno, label, line.strip()))
    return violations


if __name__ == "__main__":
    root = sys.argv[1] if len(sys.argv) > 1 else "Phase_2_RaspberryPi_Deployment"
    violations = scan(root)
    if violations:
        print(f"[FAIL] {len(violations)} PLC write violation(s) found:", file=sys.stderr)
        for path, lineno, label, line in violations:
            print(f"  {path}:{lineno} [{label}] {line}", file=sys.stderr)
        sys.exit(1)
    else:
        print(f"[OK] No PLC write violations found in {root}")
        sys.exit(0)
