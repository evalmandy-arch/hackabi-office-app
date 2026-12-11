#!/usr/bin/env python3
"""T0.2 CI gate: fail on host literals, localhost or fixed absolute URLs.

Scans git-tracked text files. Paths in scripts/no-hardcoded-hosts-allowlist.txt
are reviewed exceptions (tests, docs, WordPress, mobile T0.6 work). A line
ending with an `ho-host-allow:` comment is also an explicit, reviewed exception.
Third-party provider URLs (OAuth, package registries, GitHub) are allowed by
hostname in ALLOWED_THIRD_PARTY; tenant hosts never are.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWLIST_FILE = ROOT / "scripts" / "no-hardcoded-hosts-allowlist.txt"

PRODUCTION_HOSTS = (
    "desk.hackabi.com",
    "office.hackabi.com",
    "book.hackabi.com",
    "mail.hackabi.com",
    "hackabi.com",
    "raven.thecommit.company",
)

ALLOWED_THIRD_PARTY = {
    "github.com", "api.github.com", "raw.githubusercontent.com", "ghcr.io",
    "registry.npmjs.org", "pypi.org", "files.pythonhosted.org",
    "googleapis.com", "generativelanguage.googleapis.com", "google.com",
    "microsoftonline.com", "yahoo.com", "openai.com", "anthropic.com",
    "frappe.io", "wasm-pack", "npmjs.org", "schemas.android.com",
    "w3.org", "apache.org", "codemirror.net", "frappecloud.com", "t.me",
    "genspark.ai", "githubcopilot.com", "host.docker.internal", "localtest.me",
}

URL_RE = re.compile(r"https?://([A-Za-z0-9._-]+)")
LOOPBACK_RE = re.compile(r"\b(?:localhost|127\.0\.0\.1)\b")
INLINE_ALLOW_RE = re.compile(r"ho-host-allow:")


def tracked_files() -> list[Path]:
    out = subprocess.check_output(
        ["git", "-C", str(ROOT), "ls-files", "-z"], text=True
    )
    return [ROOT / item for item in out.split("\0") if item]


def allowlist_globs() -> list[str]:
    if not ALLOWLIST_FILE.exists():
        return []
    result = []
    for line in ALLOWLIST_FILE.read_text(encoding="utf-8").splitlines():
        pattern = line.split("#", 1)[0].strip()
        if pattern:
            result.append(pattern)
    return result


def is_allowed(path: Path) -> bool:
    rel = path.relative_to(ROOT).as_posix()
    for pattern in allowlist_globs():
        if pattern.endswith("/**"):
            if rel.startswith(pattern[:-2]):
                return True
        elif pattern.endswith("/"):
            if rel.startswith(pattern):
                return True
        elif "*" in pattern:
            import fnmatch
            if fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(path.name, pattern):
                return True
        elif rel == pattern:
            return True
    return False


def third_party_allowed(host: str) -> bool:
    return any(host == allowed or host.endswith("." + allowed) for allowed in ALLOWED_THIRD_PARTY)


def main() -> int:
    problems: list[str] = []
    for path in tracked_files():
        if not path.is_file() or is_allowed(path):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        rel = path.relative_to(ROOT).as_posix()
        for number, line in enumerate(text.splitlines(), 1):
            if INLINE_ALLOW_RE.search(line):
                continue
            for host in PRODUCTION_HOSTS:
                if host in line:
                    problems.append(f"{rel}:{number}: tenant host {host}")
            for match in URL_RE.finditer(line):
                host = match.group(1).lower()
                if host in PRODUCTION_HOSTS or (
                    not third_party_allowed(host)
                    and not host.startswith("suite-")
                    and not host.startswith("office-")
                ):
                    problems.append(f"{rel}:{number}: absolute URL host {host}")
            if re.search(r"\bDomain\s*=", line):
                problems.append(f"{rel}:{number}: cookie Domain attribute")
            if LOOPBACK_RE.search(line) and not path.name.startswith("vite.config"):
                problems.append(f"{rel}:{number}: loopback literal")

    if problems:
        print("FAIL: hardcoded hosts found (T0.2):")
        for problem in problems[:200]:
            print(" ", problem)
        if len(problems) > 200:
            print(f"  ... and {len(problems) - 200} more")
        return 1
    print("PASS: no hardcoded tenant hosts, loopback literals or cookie Domain attributes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
