#!/usr/bin/env python3
"""Baked nginx template serves precompressed static assets for the SPA."""

from __future__ import annotations

import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


class ImageSetupStaticCompressionTest(unittest.TestCase):
    def test_nginx_template_enables_static_gzip_for_spa_assets(self) -> None:
        text = (REPO / "server/image_setup.py").read_text(encoding="utf-8")
        cache = text.split("CACHE_LOCATION = ", 1)[1].split('"""', 2)[1]
        self.assertIn("gzip_static on;", cache)
        self.assertIn("application/wasm", text)


if __name__ == "__main__":
    unittest.main()
