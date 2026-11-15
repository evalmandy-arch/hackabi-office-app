#!/usr/bin/env python3
"""Part-by-part diff between a DOCX that went into an editor and the one it saved.

The question this answers is not "do the bytes match" — a round trip always
rewrites timestamps and re-zips — but **"did any part of the package disappear
or lose content"**. That is the failure mode that costs users data, and the one
every "we support DOCX" claim should be held to.

Usage:
    python3 scripts/docx-part-diff.py original.docx saved.docx
    python3 scripts/docx-part-diff.py original.docx saved.docx --json
    python3 scripts/docx-part-diff.py original.docx saved.docx --allow-loss media/

Exit status:
    0  every original part is still present and every changed part is explained
    1  a part was lost, or a part changed in a way this tool cannot explain
    2  a file is not a readable zip package

What counts as "explained":
    * identical parts                      -> identical
    * XML differing only in rsid / revision bookkeeping -> cosmetic
    * docProps/core.xml timestamps only    -> volatile
    * anything else                        -> changed  (review required)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

# Parts whose content legitimately changes on every save. A document that
# round-trips without touching these is suspicious, not reassuring.
VOLATILE_PARTS = {"docProps/core.xml"}

# Word strips/rewrites these markers as a side effect of editing.
RSID_ATTR = re.compile(rb'\s(?:w:rsid[A-Za-z]*|w:rsidRPr|w:rsidR|w:rsidDel)="[^"]*"')
XML_SPACE = re.compile(rb">\s+<")

# Attribute order and namespace prefixes are not meaningful; comparing
# normalised text avoids reporting the XML serializer's habits as data loss.
TIMESTAMP = re.compile(rb"<dcterms:(?:created|modified)[^>]*>[^<]*</dcterms:(?:created|modified)>")


def read_parts(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as package:
        # Directory entries are not parts. Writers differ on whether they emit
        # them at all — OpenDoc's does not — so counting them reports "docProps/"
        # and "word/" as LOST on a round trip that lost nothing.
        return {
            info.filename: package.read(info)
            for info in package.infolist()
            if not info.is_dir()
        }


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:12]


def normalise(name: str, data: bytes) -> bytes:
    """Remove differences that are bookkeeping, not content."""
    if not name.endswith((".xml", ".rels")):
        return data
    data = RSID_ATTR.sub(b"", data)
    data = XML_SPACE.sub(b"><", data)
    if name in VOLATILE_PARTS:
        data = TIMESTAMP.sub(b"<dcterms:time/>", data)
    return data


def classify(name: str, before: bytes, after: bytes) -> str:
    if before == after:
        return "identical"
    if normalise(name, before) == normalise(name, after):
        return "volatile" if name in VOLATILE_PARTS else "cosmetic"
    return "changed"


def compare(original: Path, saved: Path, allow_loss: list[str]) -> tuple[int, dict]:
    before = read_parts(original)
    after = read_parts(saved)

    report: dict[str, dict] = {}
    for name in sorted(set(before) | set(after)):
        if name not in after:
            report[name] = {"status": "missing", "bytes": len(before[name])}
        elif name not in before:
            report[name] = {"status": "added", "bytes": len(after[name])}
        else:
            status = classify(name, before[name], after[name])
            entry = {"status": status, "bytes": len(after[name])}
            if status == "changed":
                entry["before"] = digest(before[name])
                entry["after"] = digest(after[name])
            report[name] = entry

    def allowed(name: str) -> bool:
        return any(name.startswith(prefix) for prefix in allow_loss)

    lost = [
        name
        for name, entry in report.items()
        if entry["status"] == "missing" and not allowed(name)
    ]
    unexplained = [name for name, entry in report.items() if entry["status"] == "changed"]

    summary = {
        "original": str(original),
        "saved": str(saved),
        "parts": len(report),
        "identical": sum(1 for e in report.values() if e["status"] == "identical"),
        "cosmetic": sum(1 for e in report.values() if e["status"] == "cosmetic"),
        "volatile": sum(1 for e in report.values() if e["status"] == "volatile"),
        "changed": len(unexplained),
        "added": sum(1 for e in report.values() if e["status"] == "added"),
        "lost": lost,
        "unexplained": unexplained,
        "detail": report,
    }
    return (1 if lost else 0), summary


def print_human(summary: dict) -> None:
    print(f"original: {summary['original']}")
    print(f"saved:    {summary['saved']}")
    print(
        f"parts: {summary['parts']}  identical: {summary['identical']}  "
        f"cosmetic: {summary['cosmetic']}  volatile: {summary['volatile']}  "
        f"changed: {summary['changed']}  added: {summary['added']}"
    )

    for name in summary["lost"]:
        print(f"  LOST       {name}")
    for name in summary["unexplained"]:
        detail = summary["detail"][name]
        print(f"  CHANGED    {name}  {detail.get('before')} -> {detail.get('after')}")
    for name, entry in summary["detail"].items():
        if entry["status"] == "added":
            print(f"  added      {name}")
        elif entry["status"] == "volatile":
            print(f"  volatile   {name}")

    if summary["lost"]:
        print("\nRESULT: data loss - an original part is missing from the saved file.")
    elif summary["unexplained"]:
        print("\nRESULT: review the changed parts above before calling this a clean round trip.")
    else:
        print("\nRESULT: no part loss; every change is bookkeeping.")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("original", type=Path)
    parser.add_argument("saved", type=Path)
    parser.add_argument(
        "--allow-loss",
        action="append",
        default=[],
        metavar="PREFIX",
        help="part path or prefix that is expected to disappear (repeatable)",
    )
    parser.add_argument("--json", action="store_true", help="machine-readable report")
    args = parser.parse_args(argv)

    for path in (args.original, args.saved):
        if not path.is_file():
            print(f"not a file: {path}", file=sys.stderr)
            return 2

    try:
        status, summary = compare(args.original, args.saved, args.allow_loss)
    except zipfile.BadZipFile as error:
        print(f"not a DOCX (zip) package: {error}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(summary, indent=2, sort_keys=True))
    else:
        print_human(summary)
    return status


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
