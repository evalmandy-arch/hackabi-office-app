#!/usr/bin/env python3
"""Install the Suite chrome-parity overlays into built engine trees.

The parity pass is additive: it copies the checked-in CSS/module overlays into
the engine's served tree and links them from the engine's own HTML pages. It
never edits upstream engine JavaScript. Fails loudly when an expected anchor
is absent so a drifted build cannot silently ship without parity.

Usage: apply-parity.py <opendoc|xlsx|pptx> <engine_out_dir> <patches_dir>
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path


def insert_before(text: str, anchor: str, fragment: str, label: str) -> str:
    if fragment.strip() in text:
        return text
    if anchor not in text:
        raise SystemExit(f"apply-parity: anchor not found ({label}): {anchor!r}")
    return text.replace(anchor, fragment + anchor, 1)


def insert_after(text: str, anchor: str, fragment: str, label: str) -> str:
    if fragment.strip() in text:
        return text
    if anchor not in text:
        raise SystemExit(f"apply-parity: anchor not found ({label}): {anchor!r}")
    return text.replace(anchor, anchor + fragment, 1)


def ensure_line(text: str, line: str, label: str) -> str:
    if line.strip() in text:
        return text
    return insert_before(text, "</head>", "    " + line + "\n", label)


def opendoc(out: Path, patches: Path) -> None:
    src = patches / "opendoc" / "0038-suite-parity"
    target = out / "src"
    target.mkdir(parents=True, exist_ok=True)
    for p in sorted(src.iterdir()):
        if p.suffix in (".css", ".mjs"):
            shutil.copy2(p, target / p.name)

    page = out / "editor.html"
    text = page.read_text(encoding="utf-8")
    anchor_token = '<link rel="stylesheet" href="./src/suite.css" />'
    token_line = '    <link rel="stylesheet" href="./src/ribbon.tokens.css" />\n'
    if token_line.strip() not in text:
        text = insert_before(text, anchor_token, token_line, "opendoc suite.css")
    after = (
        '    <link rel="stylesheet" href="./src/parity.css" />\n'
        '    <link rel="stylesheet" href="./src/parity.slides_phone.css" />\n'
        '    <link rel="stylesheet" href="./src/header_parity.css" />\n'
    )
    text = insert_after(text, anchor_token, after, "opendoc parity css")
    scripts = (
        '    <script type="module" src="./src/phone_ribbon_shell.mjs"></script>\n'
        '    <script type="module" src="./src/ribbon_phone_parity.mjs"></script>\n'
        '    <script type="module" src="./src/header_parity.mjs"></script>\n'
        '    <script type="module" src="./src/enterprise_share.mjs"></script>\n'
    )
    host = '<script src="./suite-host.js" defer></script>'
    if host not in text:
        raise SystemExit("apply-parity: opendoc suite-host.js tag not found")
    text = insert_after(text, host, "\n" + scripts.rstrip("\n"), "opendoc parity scripts")
    page.write_text(text, encoding="utf-8")
    print("opendoc: chrome parity overlay installed")


def xlsx(out: Path, patches: Path) -> None:
    src = patches / "xlsx"
    for p in sorted(src.iterdir()):
        if p.is_file():
            shutil.copy2(p, out / p.name)

    page = out / "editor.html"
    text = page.read_text(encoding="utf-8")
    text = ensure_line(text, '<link rel="stylesheet" href="./enterprise_share.css" />', "xlsx editor css")
    anchor = '<script type="module" src="./editor.js?v=39"></script>'
    if anchor not in text:
        raise SystemExit("apply-parity: xlsx editor.js?v=39 anchor not found")
    text = insert_after(text, anchor, '\n    <script type="module" src="./enterprise_share.mjs"></script>', "xlsx editor script")
    page.write_text(text, encoding="utf-8")

    shell = out / "suite.html"
    text = shell.read_text(encoding="utf-8")
    text = ensure_line(text, '<link rel="stylesheet" href="./enterprise_share.css" />', "xlsx suite css")
    host = '<script type="module" src="./suite-host.js"></script>'
    if host not in text:
        raise SystemExit("apply-parity: xlsx suite-host.js tag not found")
    text = insert_before(
        text,
        host,
        '    <script type="module" src="./enterprise_share.mjs"></script>\n'
        '    <script type="module" src="./sheets_share_button.mjs"></script>\n',
        "xlsx suite scripts",
    )
    shell.write_text(text, encoding="utf-8")
    print("xlsx: chrome parity overlay installed")


def pptx(out: Path, patches: Path) -> None:
    src = patches / "pptx"
    for p in sorted(src.iterdir()):
        if p.is_file():
            shutil.copy2(p, out / p.name)

    page = out / "editor.html"
    text = page.read_text(encoding="utf-8")
    text = ensure_line(text, '<link rel="stylesheet" href="./enterprise_share.css" />', "pptx css")
    editor = '<script type="module" src="./editor.js"></script>'
    if editor not in text:
        raise SystemExit("apply-parity: pptx editor.js anchor not found")
    text = insert_before(
        text,
        editor,
        '      <script type="module" src="./slides_open_page.mjs"></script>\n',
        "pptx slides_open_page",
    )
    text = insert_after(
        text,
        editor,
        '\n      <script type="module" src="./enterprise_share.mjs"></script>',
        "pptx enterprise_share",
    )
    page.write_text(text, encoding="utf-8")
    print("pptx: chrome parity overlay installed")


def main() -> int:
    if len(sys.argv) != 4:
        print(__doc__, file=sys.stderr)
        return 2
    engine, out, patches = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    {"opendoc": opendoc, "xlsx": xlsx, "pptx": pptx}[engine](out, patches)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
