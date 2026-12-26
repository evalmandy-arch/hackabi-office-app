#!/usr/bin/env python3
"""Every `step <name> <command>` in a gate script must call an existing function.

Usage: check_gate_steps.py scripts/ci/tenant_verify.sh [...]
Exit 1 when a step calls a shell function that is not defined.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

STEP = re.compile(r"^\s*step\s+(\w+)\s+(\w+)", re.M)
FUNC = re.compile(r"^(\w+)\(\)\s*\{", re.M)
COMMANDS = {"bash", "sh", "python3", "python", "node", "docker", "make"}


def check(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    functions = set(FUNC.findall(text))
    missing = []
    for name, command in STEP.findall(text):
        if command in COMMANDS:
            continue
        if command not in functions:
            missing.append(f"{path}: step {name} calls missing function {command}")
    print(f"{path}: {len(functions)} functions, {len(STEP.findall(text))} step calls")
    return missing


def main() -> int:
    paths = [Path(p) for p in sys.argv[1:]] or [Path("scripts/ci/tenant_verify.sh")]
    problems = [line for path in paths for line in check(path)]
    for line in problems:
        print(line)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
