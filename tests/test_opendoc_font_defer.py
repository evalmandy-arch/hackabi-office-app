#!/usr/bin/env python3
"""OpenDoc mobile font deferral keeps Noto TTFs off the first-paint path."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "server/customizations"))

from patch_opendoc_font_defer import patch_text  # noqa: E402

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
        self.assertIn("engine-ready", out)
        self.assertIn("requestIdleCallback", out)
        self.assertIn("Promise.allSettled(HoEager.map", out)  # desktop HoEager=Pa
        self.assertEqual(patch_text(out)[0], out)


if __name__ == "__main__":
    unittest.main()
