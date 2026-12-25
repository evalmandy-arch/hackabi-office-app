#!/usr/bin/env python3
"""Detects whether the upstream Flow launcher bug is still present.

Compares the **pristine** launcher.py at the pinned Frappe SHA - fetched from
GitHub, or read from a local copy with --pristine - never the patched bench.

Exit 0: the bug is present upstream, keep our guard patch.
Exit 1: upstream changed (guard present or the status_code check gone):
        re-evaluate our patch.
Exit 2: the pristine source could not be read.

Usage: check_flow_launcher_guard.py [--pristine PATH] [--sha SHA]
"""

from __future__ import annotations

import argparse
import urllib.request
from pathlib import Path

PINNED_SHA = "d55593311f2767abf58c3ed588f69f0a24b249d8"
URL = "https://raw.githubusercontent.com/frappe/frappe/{sha}/frappe/flow/launcher.py"


def load(pristine: str | None, sha: str) -> str:
    if pristine:
        return Path(pristine).read_text(encoding="utf-8")
    with urllib.request.urlopen(URL.format(sha=sha), timeout=30) as response:
        return response.read().decode("utf-8")


def classify(text: str) -> tuple[int, str]:
    guarded = "response is None" in text or "request is None" in text
    reads_status = "response.status_code" in text
    if reads_status and not guarded:
        return 0, "BUG PRESENT upstream: keep the guard patch"
    if guarded:
        return 1, "UPSTREAM FIXED (guard present): drop our patch"
    return 1, "UPSTREAM CHANGED (no status_code check): re-evaluate our patch"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pristine", help="local pristine launcher.py instead of fetching")
    parser.add_argument("--sha", default=PINNED_SHA, help="Frappe SHA to compare against")
    args = parser.parse_args()
    try:
        text = load(args.pristine, args.sha)
    except Exception as error:  # noqa: BLE001 - network/file problems are one outcome
        print(f"cannot read pristine launcher.py: {error}")
        return 2
    code, message = classify(text)
    source = args.pristine or f"frappe@{args.sha[:8]}"
    print(f"{source}: {message}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
