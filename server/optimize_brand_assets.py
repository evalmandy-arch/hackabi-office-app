"""Optimize the launcher's brand PNGs in place (256-colour palette, lossless metadata).

These are flat vector-derived logos with at most ~22k antialiasing colours.
Quantising to 256 palette entries with Pillow's fast octree keeps the artwork
visually identical while cutting ~375 KB of launcher first paint to ~51 KB.
Run from the repo root: python3 server/optimize_brand_assets.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parent.parent
BRAND = REPO / "server/frontend/src/assets/brand"
PWA_ICON = REPO / "server/frontend/public/pwa/suite/icon-512.png"


def optimize(path: Path) -> tuple[int, int]:
    before = path.stat().st_size
    with Image.open(path) as img:
        size = img.size
        quantized = img.convert("RGBA").quantize(colors=256, method=Image.Quantize.FASTOCTREE)
        quantized.save(path, format="PNG", optimize=True)
    print(f"{path.name}: {before} -> {path.stat().st_size} bytes")
    return before, path.stat().st_size


def main() -> None:
    for name in ("logo-lockup-dark.png", "logo-lockup-light.png", "app-icon.png"):
        optimize(BRAND / name)
    if PWA_ICON.is_file():
        optimize(PWA_ICON)


if __name__ == "__main__":
    main()
