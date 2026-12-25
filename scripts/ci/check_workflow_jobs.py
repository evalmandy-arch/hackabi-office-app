#!/usr/bin/env python3
"""A merge must not drop a workflow job that existed on the base branch.

Usage: check_workflow_jobs.py <base-ref> <head-ref>
Reads .github/workflows/*.yml from both refs with `git show`.
Exit 1 listing every job present in the base and missing from the head.
"""

from __future__ import annotations

import subprocess
import sys

import yaml


def workflows(ref: str) -> dict[str, dict]:
    listing = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", ref, ".github/workflows/"],
        capture_output=True, text=True, check=True,
    ).stdout.split()
    found = {}
    for path in listing:
        if not path.endswith((".yml", ".yaml")):
            continue
        text = subprocess.run(["git", "show", f"{ref}:{path}"], capture_output=True, text=True, check=True).stdout
        try:
            data = yaml.safe_load(text) or {}
        except yaml.YAMLError:
            continue
        found[path] = set((data.get("jobs") or {}).keys())
    return found


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    base, head = sys.argv[1], sys.argv[2]
    base_jobs, head_jobs = workflows(base), workflows(head)
    missing = []
    for path, jobs in base_jobs.items():
        gone = sorted(jobs - head_jobs.get(path, set()))
        if gone:
            missing.append(f"{path}: {', '.join(gone)} present in {base}, missing from {head}")
    for line in missing:
        print(line)
    print(f"{sum(len(j) for j in base_jobs.values())} jobs on {base}, checked against {head}")
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
