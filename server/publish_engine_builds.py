"""Publish deterministic versioned engine builds next to the root engine trees.

The frontend resolves `/assets/suite/unified/<engine>/current.json` and opens
`<engine>/<build>/<page>`. The CI engine build produces the engine tree at the
root of `<unified>/<engine>/`; this step adds the content-addressed build
directory (hardlinks, so no extra bytes in the layer) and `current.json`.

Deterministic: the build id is a hash of the tree's relative paths + contents,
and current.json carries no timestamps, so cold/warm image builds are identical.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

ENGINES = {
    "opendoc": ("editor.html", "pkg/casual_doc_wasm_bg.wasm"),
    "xlsx": ("suite.html", "pkg/casual_calc_wasm_bg.wasm"),
    "pptx": ("editor.html", "pkg/casual_slide_wasm_bg.wasm"),
}
SKIP_TOP = {"current.json"}


def tree_hash(root: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    count = 0
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        top = rel.split("/", 1)[0]
        if top in SKIP_TOP or (len(top) >= 8 and all(c in "0123456789abcdef" for c in top)):
            continue
        digest.update(rel.encode())
        digest.update(b"\0")
        digest.update(hashlib.sha256(p.read_bytes()).digest())
        count += 1
    return digest.hexdigest()[:12], count


def publish(unified: Path, engine: str, page: str, wasm: str) -> None:
    root = unified / engine
    if not (root / page).is_file() or not (root / wasm).is_file():
        # The TEST-only stand-in base ships placeholder engine pages, not real
        # wasm trees; the real image's check.py fails closed if current.json is
        # missing, so skipping here cannot hide a broken release build.
        print(f"skipping {engine}: no complete engine tree at {root}")
        return
    entries = []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        top = rel.parts[0]
        if top in SKIP_TOP or (len(top) >= 8 and all(c in "0123456789abcdef" for c in top)):
            continue
        entries.append((p, rel))
    build, files = tree_hash(root)
    dest = root / build
    if not dest.is_dir():
        dest.mkdir(parents=True)
        for p, rel in entries:
            if p.is_dir():
                (dest / rel).mkdir(parents=True, exist_ok=True)
            else:
                target = dest / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.link(p, target)
                except OSError:
                    shutil.copy2(p, target)
    manifest = {
        "build": build,
        "engine": engine,
        "files": files,
        "wasm": (root / wasm).stat().st_size,
    }
    (root / "current.json").write_text(json.dumps(manifest, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"published {engine} build {build} ({files} files)")


def main() -> int:
    unified = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/frappe/frappe-bench/apps/suite/suite/public/unified")
    for engine, (page, wasm) in ENGINES.items():
        publish(unified, engine, page, wasm)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
