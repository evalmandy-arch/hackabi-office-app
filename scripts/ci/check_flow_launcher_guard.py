#!/usr/bin/env python3
"""Detects whether the upstream Flow launcher bug is still present.

Exit 0: the bug is present, keep our guard patch.
Exit 1: upstream changed (guard or check gone) - re-evaluate and drop the guard.

Usage: check_flow_launcher_guard.py [path to frappe/flow/launcher.py]
Default: $FLOW_LAUNCHER, else the local scratch bench.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

DEFAULT = Path.home() / ".cache/ho-verify/frappe-bench/apps/frappe/frappe/flow/launcher.py"


def main() -> int:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("FLOW_LAUNCHER", DEFAULT))
    if not path.is_file():
        print(f"launcher.py not found at {path}")
        return 2
    text = path.read_text(encoding="utf-8")
    guarded = "response is None" in text
    reads_status = "response.status_code" in text
    if guarded or not reads_status:
        print(f"UPSTREAM CHANGED in {path}: guard={guarded} status_code={reads_status}")
        print("Re-evaluate our patch: the bug may be fixed upstream.")
        return 1
    print(f"BUG PRESENT in {path}: keep the guard patch")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
