#!/usr/bin/env python3
# Adds the AI dock's one script tag to an engine's `editor.html`.
#
# The dock is engine-side: fourteen modules plus a stylesheet that live in
# `ai/` beside `editor.js`, mounted by `ai/ai_init.mjs`. The engine's own entry
# point cannot be patched to import it (`editor.js` is upstream's file, and a
# reversed patch would be lost on the next build), so the page carries one tag.
#
# Idempotent by marker: running twice leaves one tag. Fails loudly if the page
# has no `</body>`, because a silently unwired page is an engine with no AI.
#
#   wire-ai-dock.py <editor.html>
import sys
from pathlib import Path

TAG = '<script type="module" src="./ai/ai_init.mjs"></script>'
MARKER = "ai_init.mjs"


def main() -> int:
    if len(sys.argv) != 2:
        print(f"usage: {Path(sys.argv[0]).name} <editor.html>", file=sys.stderr)
        return 2
    path = Path(sys.argv[1])
    if not path.is_file():
        print(f"no such page: {path}", file=sys.stderr)
        return 1

    page = path.read_text(encoding="utf-8")
    if MARKER in page:
        print(f"   ai dock already wired: {path.name}")
        return 0
    if "</body>" not in page:
        print(f"{path}: no </body> to put the dock tag before", file=sys.stderr)
        return 1

    # Last </body>: the page's, not one inside a template string.
    at = page.rfind("</body>")
    path.write_text(f"{page[:at]}    {TAG}\n{page[at:]}", encoding="utf-8")
    print(f"   ai dock wired: {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
