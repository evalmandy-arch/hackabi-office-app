"""Write precompressed `.gz` companions next to hashed SPA assets at image build.

The frontend nginx serves `/assets` with `gzip_static on;`, so a browser asking
for `Accept-Encoding: gzip` gets the precompressed bytes with no per-request CPU.
Companions are written with `mtime=0` so repeated image builds stay deterministic.
"""

from __future__ import annotations

import gzip
import sys
from pathlib import Path

TYPES = {".js", ".mjs", ".css", ".json", ".svg", ".woff", ".woff2", ".ttf", ".txt", ".html"}
MIN_BYTES = 2048


def precompress(root: Path) -> int:
    files = sorted(
        p
        for p in root.rglob("*")
        if p.is_file()
        and p.suffix in TYPES
        and p.stat().st_size >= MIN_BYTES
    )
    written = 0
    for p in files:
        out = Path(str(p) + ".gz")
        if out.exists() and out.stat().st_mtime >= p.stat().st_mtime:
            continue
        with p.open("rb") as src, out.open("wb") as dst:
            with gzip.GzipFile(filename="", mode="wb", compresslevel=9, mtime=0, fileobj=dst) as gz:
                gz.write(src.read())
        written += 1
    return written


def main() -> None:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/frappe/frappe-bench/sites/assets/suite/frontend/assets")
    if not root.is_dir():
        # Optimisation-only step: a stub/stand-in image may have suite.html
        # without the hashed asset directory; never fail the image build.
        print(f"precompress-spa: assets directory absent ({root}); skipping")
        return
    print(f"precompress-spa: wrote {precompress(root)} .gz companions in {root}")


if __name__ == "__main__":
    main()
