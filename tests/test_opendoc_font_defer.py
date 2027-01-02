#!/usr/bin/env python3
"""OpenDoc mobile font deferral keeps Noto TTFs off the first-paint path."""

from __future__ import annotations

import gzip
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "server/customizations"))

import patch_opendoc_font_defer as mod  # noqa: E402
from patch_opendoc_font_defer import patch_root, patch_text  # noqa: E402

SNIPPET = 'let s=[],l=await Promise.allSettled(Pa.map(u=>uf(u.url,e.fontCache))),c=l.filter'
CLEANUP = 'for(let u of Pa)e.fontCache.delete(u.url);for(let[u,h]of l.entries())'


class OpenDocFontDeferTest(unittest.TestCase):
    def test_inserts_mobile_deferral_and_is_idempotent(self) -> None:
        src = (
            "function lA(e){async function t(r,a=e.doc,i=e.fontState){if(!a||i.retired)return[];"
            + SNIPPET
            + "});" + CLEANUP
        )
        out, actions = patch_text(src)
        self.assertTrue(any("mobile" in a for a in actions))
        self.assertIn("innerWidth<640", out)
        self.assertIn("Noto(Sans|Serif)", out)
        self.assertIn("requestIdleCallback", out)
        self.assertIn("Promise.allSettled(HoEager.map", out)  # desktop HoEager=Pa
        self.assertEqual(patch_text(out)[0], out)

    def test_noto_loads_only_on_user_selection(self) -> None:
        src = "x" + SNIPPET + "});" + CLEANUP
        out, _ = patch_text(src)
        self.assertNotIn("MutationObserver", out)
        self.assertNotIn("setInterval", out)
        self.assertNotIn("setTimeout(onReady", out)
        self.assertIn('window.addEventListener("click"', out)
        self.assertIn('window.addEventListener("change"', out)
        self.assertIn("/Noto(Sans|Serif)/i.test(", out)
        self.assertIn("if(!i.hoHeavyFired)", out)

    def test_patch_root_only_touches_unpublished_tree_and_refreshes_companions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            main = root / "src/main.js"
            src = "function lA(e){" + SNIPPET + "});" + CLEANUP
            main.parent.mkdir()
            main.write_text(src, encoding="utf-8")
            gz = Path(str(main) + ".gz")
            with gz.open("wb") as raw:
                with gzip.GzipFile(filename="", mode="wb", compresslevel=9, mtime=0, fileobj=raw) as g:
                    g.write(src.encode())
            old_gz = gz.read_bytes()
            published = root / "93dedfbc95267fc5/src/main.js"
            published.parent.mkdir(parents=True)
            published.write_text(src, encoding="utf-8")

            patch_root(root)
            self.assertIn("HoHeavy", main.read_text(encoding="utf-8"))
            self.assertNotEqual(gz.read_bytes(), old_gz)
            with gz.open("rb") as raw, gzip.GzipFile(fileobj=raw) as reader:
                self.assertEqual(reader.read(), main.read_bytes())
            self.assertEqual(published.read_text(encoding="utf-8"), src)
            patch_root(root)  # idempotent

    def test_patch_root_fails_loudly_when_main_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                patch_root(Path(tmp))

    def test_unknown_engine_skips_by_default_but_fails_strict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            main = root / "src/main.js"
            main.parent.mkdir()
            main.write_text("var unrelatedMinifiedBuild = 1;", encoding="utf-8")
            self.assertFalse(patch_root(root))
            with self.assertRaises(SystemExit):
                patch_root(root, strict=True)

    def test_main_resolves_root_opendoc_tree(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "apps/suite/suite/public/unified/opendoc"
            main = root / "src/main.js"
            main.parent.mkdir(parents=True)
            main.write_text("x" + SNIPPET + "});" + CLEANUP, encoding="utf-8")
            with mock.patch.object(sys, "argv", ["patch_opendoc_font_defer.py", str(Path(tmp))]):
                mod.main()
            self.assertIn("HoHeavy", main.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
