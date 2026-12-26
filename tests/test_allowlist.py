"""No temporary allowlist entry may outlive its task (T0.4 acceptance)."""

from __future__ import annotations

import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ALLOWLIST = REPO / "scripts" / "no-hardcoded-hosts-allowlist.txt"


class AllowlistTest(unittest.TestCase):
    def test_no_entry_tagged_t0_4_remains(self):
        offenders = [
            line
            for line in ALLOWLIST.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#") and "T0.4" in line
        ]
        self.assertEqual(offenders, [], "T0.4 allowlist entries must be retired")


if __name__ == "__main__":
    unittest.main()
