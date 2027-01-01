#!/usr/bin/env python3
"""Flow launcher patch: bottom-sheet mobile layout and no idle island prefetch."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "server/customizations"))

from patch_flow_mobile_dock import patch_text  # noqa: E402

SOURCE = """\t\tif (this.state.open) this.open({ focus: false, slide: false });
\t\telse prefetch_island();
@media (max-width: ${PHONE_WIDTH - 1}px) {
\t.panel { inset: 0; width: auto; height: auto; }
\t.window { border-width: 0; }
\t.edge { display: none; }
}
"""


class FlowMobileDockTest(unittest.TestCase):
    def test_bottom_sheet_and_no_idle_prefetch(self) -> None:
        out, actions = patch_text(SOURCE)
        self.assertTrue(any("bottom-sheet" in a for a in actions))
        self.assertTrue(any("prefetch" in a for a in actions))
        self.assertIn("bottom sheet, so the editor stays visible", out)
        self.assertIn("height: min(70vh", out)
        self.assertNotIn("else prefetch_island();", out)
        self.assertEqual(patch_text(out)[0], out)


if __name__ == "__main__":
    unittest.main()
