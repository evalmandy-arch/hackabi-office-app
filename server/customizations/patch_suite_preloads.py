"""Trim Vite's modulepreload hints in suite.html to the entry's static imports.

Vite emits one `modulepreload` per shared chunk, so `/suite` preloaded 80 files
(~2.3 MB raw) on first paint, most belonging to lazy apps that are not on the
launcher. Modulepreload is only a hint: keep the entry's real static imports
and drop the rest, so lazy app chunks load on demand.

Idempotent; fails the image build if the built entry cannot be found.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

STATIC_IMPORT = re.compile(r'(?:from|import)\s*["\']\./([A-Za-z0-9_.-]+\.js)["\']')
PRELOAD_LINE = re.compile(
    r'^[ \t]*<link rel="modulepreload"[^>]*href="([^"]+)"[^>]*>[ \t]*\n?',
    re.MULTILINE,
)
ENTRY_SCRIPT = re.compile(r'<script type="module"[^>]*src="([^"]+)"')


def trim_suite_html(html: str, entry_js: str) -> tuple[str, list[str], int]:
    """Return (new_html, kept_basenames, removed_count)."""
    needed = set(STATIC_IMPORT.findall(entry_js))
    kept: list[str] = []

    def keep(match: re.Match[str]) -> str:
        href = match.group(1)
        basename = href.rsplit("/", 1)[-1]
        if basename in needed:
            kept.append(basename)
            return match.group(0)
        return ""

    out = PRELOAD_LINE.sub(keep, html)
    return out, kept, len(PRELOAD_LINE.findall(html)) - len(kept)


def patch_bench(bench: Path, optional: bool = False) -> None:
    if not bench.is_dir():
        raise SystemExit(f"bench not found: {bench}")
    html_path = bench / "apps/suite/suite/www/suite.html"
    if not html_path.is_file():
        if optional:
            print(f"suite-preloads: {html_path} absent; skipping")
            return
        raise SystemExit(f"suite.html not found: {html_path}")
    html = html_path.read_text(encoding="utf-8")
    entry = ENTRY_SCRIPT.search(html)
    if not entry:
        raise SystemExit(f"entry module script not found in {html_path}")
    entry_path = bench / "sites" / entry.group(1).lstrip("/")
    if not entry_path.is_file():
        # The release gate builds against a stub `bench build` image that ships
        # suite.html without hashed assets. `--optional` lets the image build
        # skip the trim there; a real/live bench missing the entry is fatal.
        if optional:
            print(f"suite-preloads: entry JS absent ({entry_path.name}); skipping")
            return
        raise SystemExit(f"entry JS not found: {entry_path}")
    out, kept, removed = trim_suite_html(html, entry_path.read_text(encoding="utf-8"))
    if out != html:
        html_path.write_text(out, encoding="utf-8")
    print(f"suite-preloads: kept {len(kept)} static preloads; removed {removed} lazy preloads")


if __name__ == "__main__":
    optional = "--optional" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--optional"]
    patch_bench(Path(args[0] if args else "/home/frappe/frappe-bench"), optional=optional)
