#!/usr/bin/env python3
"""/suite keeps modulepreloads only for the entry's static imports."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "server/customizations"))

from patch_suite_preloads import patch_bench, trim_suite_html  # noqa: E402

HTML = """  <head>
    <link rel="modulepreload" crossorigin href="/assets/suite/frontend/assets/vue-Cuy3iX4I.js">
    <link rel="modulepreload" crossorigin href="/assets/suite/frontend/assets/lazy-AppChunk.js">
    <link rel="stylesheet" crossorigin href="/assets/suite/frontend/assets/index-BFAvQ1wp.css">
    <script type="module" crossorigin src="/assets/suite/frontend/assets/index-BrHwS-Vp.js"></script>
  </head>
"""
ENTRY_JS = 'import{a}from"./vue-Cuy3iX4I.js";import("./lazy-AppChunk.js")'


class SuitePreloadsTest(unittest.TestCase):
    def test_keeps_only_static_import_preloads_and_is_idempotent(self) -> None:
        out, kept, removed = trim_suite_html(HTML, ENTRY_JS)
        self.assertEqual(kept, ["vue-Cuy3iX4I.js"])
        self.assertEqual(removed, 1)
        self.assertIn('href="/assets/suite/frontend/assets/vue-Cuy3iX4I.js"', out)
        self.assertNotIn("lazy-AppChunk.js", out)
        self.assertIn('rel="stylesheet"', out)
        self.assertIn('type="module"', out)
        again, kept2, removed2 = trim_suite_html(out, ENTRY_JS)
        self.assertEqual((again, kept2, removed2), (out, kept, 0))

    def test_missing_entry_is_optional_in_image_builds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bench = Path(tmp)
            www = bench / "apps/suite/suite/www"
            www.mkdir(parents=True)
            (www / "suite.html").write_text(HTML, encoding="utf-8")
            with self.assertRaises(SystemExit):
                patch_bench(bench)
            # Stub release image: suite.html exists, hashed entry JS does not.
            patch_bench(bench, optional=True)


if __name__ == "__main__":
    unittest.main()
