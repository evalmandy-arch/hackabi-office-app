#!/usr/bin/env python3
"""Apply the Flow launcher None-response guard to a Frappe source tree.

Frappe's add_to_page(response, request) reads response.status_code without
checking that response/request are not None; Frappe's own hook can pass None.
This patch inserts an early guard, is idempotent, and refuses to patch a source
that no longer matches the expected upstream shape.

Usage: patch_flow_launcher.py <path-to-frappe/flow/launcher.py>
Exit 0: patched (or already patched)
Exit 1: upstream changed unexpectedly; re-evaluate
"""
from __future__ import annotations

import sys
from pathlib import Path

GUARD = "\tif response is None or request is None:\n\t\treturn\n\n"
ANCHOR = 'def add_to_page(response, request):\n'


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: patch_flow_launcher.py <launcher.py>", file=sys.stderr)
        return 1
    path = Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")
    if "if response is None or request is None:" in text:
        print(f"already patched: {path}")
        return 0
    if "response.status_code" not in text or ANCHOR not in text:
        print(f"unexpected upstream shape in {path}; re-evaluate patch", file=sys.stderr)
        return 1
    # Insert the guard after add_to_page's docstring, before its first if.
    marker = '\tif (\n\t\trequest.method != "GET"'
    if marker not in text:
        print(f"guard insertion point missing in {path}; re-evaluate patch", file=sys.stderr)
        return 1
    patched = text.replace(marker, GUARD + marker, 1)
    path.write_text(patched, encoding="utf-8")
    print(f"patched: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
