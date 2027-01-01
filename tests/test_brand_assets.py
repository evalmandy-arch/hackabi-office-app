#!/usr/bin/env python3
"""Launcher brand PNGs stay small for first paint on mobile."""

from __future__ import annotations

import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BRAND = REPO / "server/frontend/src/assets/brand"

EXPECTED = {
    "logo-lockup-dark.png": (831, 320),
    "logo-lockup-light.png": (789, 318),
    "app-icon.png": (512, 512),
}


class BrandAssetsTest(unittest.TestCase):
    def test_optimized_brand_pngs_keep_dimensions_and_are_small(self) -> None:
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow unavailable")
        for name, size in EXPECTED.items():
            path = BRAND / name
            self.assertLess(path.stat().st_size, 30_000, f"{name} is too large")
            with Image.open(path) as img:
                self.assertEqual(img.size, size, f"{name} dimensions changed")


if __name__ == "__main__":
    unittest.main()
