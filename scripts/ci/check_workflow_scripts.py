#!/usr/bin/env python3
"""A workflow must not reference a scripts/ci file that is absent from the tree.

Usage: check_workflow_scripts.py [root]
Scans .github/workflows/*.yml for `scripts/ci/<name>` and checks the file exists
under the given root (default: the current directory).
Exit 1 for every dangling reference.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REF = re.compile(r"scripts/ci/[A-Za-z0-9_.-]+")


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    missing = []
    checked = 0
    for workflow in sorted((root / ".github/workflows").glob("*.yml")):
        text = workflow.read_text(encoding="utf-8")
        for ref in sorted(set(REF.findall(text))):
            checked += 1
            if not (root / ref).exists():
                missing.append(f"{workflow.name}: references {ref}, which does not exist")
    for line in missing:
        print(line)
    print(f"{checked} scripts/ci references checked under {root}")
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
