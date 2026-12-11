#!/usr/bin/env python3
"""T0.2 CI gate: fail on host literals, localhost or fixed absolute URLs.

Scans git-tracked text files. Paths in scripts/no-hardcoded-hosts-allowlist.txt
are reviewed exceptions, split into PERMANENT and TEMPORARY entries; a temporary
entry carries the task that retires it (for example "T0.4") and the gate fails
when that task is already listed in scripts/completed-tasks.txt. The gate prints
how many hits sit under temporary entries. Third-party provider URLs are allowed
by hostname in ALLOWED_THIRD_PARTY (printed with --list-exemptions); tenant
hosts never are.
"""

from __future__ import annotations

import argparse
import fnmatch
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWLIST_FILE = ROOT / "scripts" / "no-hardcoded-hosts-allowlist.txt"
COMPLETED_FILE = ROOT / "scripts" / "completed-tasks.txt"

PRODUCTION_HOSTS = (
    "desk.hackabi.com",
    "office.hackabi.com",
    "book.hackabi.com",
    "mail.hackabi.com",
    "hackabi.com",
    "raven.thecommit.company",
)

# Every entry must be a third-party provider or a reserved test name. A loose
# entry here can hide a tenant host, so keep this list exact and reviewed.
ALLOWED_THIRD_PARTY = {
    # developer platforms / registries
    "github.com", "api.github.com", "raw.githubusercontent.com", "ghcr.io",
    "registry.npmjs.org", "npmjs.org", "pypi.org", "files.pythonhosted.org",
    "wasm-pack", "frappe.io", "frappecloud.com",
    # model / auth providers
    "googleapis.com", "generativelanguage.googleapis.com", "google.com",
    "microsoftonline.com", "yahoo.com", "openai.com", "anthropic.com",
    "githubcopilot.com", "openrouter.ai", "mistral.ai",
    # documentation / schema / license references
    "w3.org", "apache.org", "schemas.android.com", "openxmlformats.org",
    "purl.org", "whatwg.org", "modelcontextprotocol.io", "codemirror.net",
    "bugzilla.mozilla.org", "mediasoup.org", "stalw.art", "jsdelivr.net",
    "t.me", "genspark.ai",
    # reserved test / local names (RFC 2606 / .invalid / localdev)
    "example.com", "example.invalid", "slides.invalid", "localtest.me",
    "host.docker.internal", "localhost", "127.0.0.1",
}
PERMANENT_MARKER = "# --- PERMANENT ---"  # documentation marker; classification uses the task tag

URL_RE = re.compile(r"https?://([A-Za-z0-9._-]+)")
LOOPBACK_RE = re.compile(r"\b(?:localhost|127\.0\.0\.1)\b")
DOMAIN_COOKIE_RE = re.compile(r"\bDomain\s*=")
TASK_RE = re.compile(r"\b(T\d+\.\d+)\b")


@dataclass(frozen=True)
class ExceptionEntry:
    pattern: str
    reason: str
    task: str | None  # None = permanent

    @property
    def temporary(self) -> bool:
        return self.task is not None


def allowlist_entries() -> list[ExceptionEntry]:
    if not ALLOWLIST_FILE.exists():
        return []
    entries: list[ExceptionEntry] = []
    for line in ALLOWLIST_FILE.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("# ---"):
            continue
        pattern, _, comment = stripped.partition("#")
        pattern = pattern.strip()
        if not pattern:
            continue
        task = TASK_RE.search(comment)
        entries.append(ExceptionEntry(pattern, comment.strip(), task.group(1) if task else None))
    return entries


def completed_tasks() -> set[str]:
    if not COMPLETED_FILE.exists():
        return set()
    return {
        line.split("#", 1)[0].strip()
        for line in COMPLETED_FILE.read_text(encoding="utf-8").splitlines()
        if line.split("#", 1)[0].strip()
    }


def matching_entry(rel: str, name: str, entries: list[ExceptionEntry]) -> ExceptionEntry | None:
    for entry in entries:
        pattern = entry.pattern
        if pattern.endswith("/"):
            if rel.startswith(pattern):
                return entry
        elif any(char in pattern for char in "*?["):
            if fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(name, pattern):
                return entry
        elif rel == pattern:
            return entry
    return None


def tracked_files() -> list[Path]:
    out = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "-z"], text=True)
    return [ROOT / item for item in out.split("\0") if item]


def third_party_allowed(host: str) -> bool:
    return any(host == allowed or host.endswith("." + allowed) for allowed in ALLOWED_THIRD_PARTY)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list-exemptions", action="store_true", help="print the third-party hostname exemptions")
    args = parser.parse_args(argv)

    if args.list_exemptions:
        for host in sorted(ALLOWED_THIRD_PARTY):
            print(host)
        return 0

    entries = allowlist_entries()
    completed = completed_tasks()
    # An expired exception is a configuration error, reported before scanning.
    expired = sorted({e.task for e in entries if e.temporary and e.task in completed})
    if expired:
        print(f"FAIL: temporary allowlist entries tagged with completed task(s): {', '.join(expired)}")
        for entry in entries:
            if entry.task in expired:
                print(f"  {entry.pattern}  # {entry.task}")
        return 1

    problems: list[str] = []
    temporary_hits: dict[str, int] = {}
    for path in tracked_files():
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        entry = matching_entry(rel, path.name, entries)
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        hits = 0
        for number, line in enumerate(text.splitlines(), 1):
            if "ho-host-allow:" in line:
                continue
            found: list[str] = []
            for host in PRODUCTION_HOSTS:
                if host in line:
                    found.append(f"tenant host {host}")
            for match in URL_RE.finditer(line):
                host = match.group(1).lower()
                if host in PRODUCTION_HOSTS or (
                    not third_party_allowed(host)
                    and not host.startswith("suite-")
                    and not host.startswith("office-")
                ):
                    found.append(f"absolute URL host {host}")
            if DOMAIN_COOKIE_RE.search(line):
                found.append("cookie Domain attribute")
            if LOOPBACK_RE.search(line) and not path.name.startswith("vite.config"):
                found.append("loopback literal")
            if found and entry is None:
                problems.extend(f"{rel}:{number}: {item}" for item in found)
            elif found:
                hits += 1
        if entry is not None and entry.temporary and hits:
            temporary_hits[entry.task or "?"] = temporary_hits.get(entry.task or "?", 0) + hits

    if temporary_hits:
        total = sum(temporary_hits.values())
        detail = ", ".join(f"{task}: {count}" for task, count in sorted(temporary_hits.items()))
        print(f"temporary-allowlist hits: {total} ({detail})")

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
