#!/usr/bin/env python3
"""Lightweight mobile quick-view payload helper."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "server"))

from suite.drive.api.quick_view import quick_view_payload  # noqa: E402


class QuickViewTest(unittest.TestCase):
    def test_truncates_long_text_and_keeps_metadata(self) -> None:
        payload = quick_view_payload(
            {"name": "abc", "file_name": "Notes.docx", "can_write": True},
            "x" * 100,
            limit=40,
        )
        self.assertEqual(payload["name"], "abc")
        self.assertEqual(payload["file_name"], "Notes.docx")
        self.assertEqual(payload["text"], "x" * 40)
        self.assertTrue(payload["truncated"])
        self.assertTrue(payload["can_write"])

    def test_short_text_is_not_truncated(self) -> None:
        payload = quick_view_payload({"name": "abc", "file_name": "a.xlsx"}, "hello", limit=40)
        self.assertEqual(payload["text"], "hello")
        self.assertFalse(payload["truncated"])

    def test_endpoint_accepts_post_like_frappe_ui_call(self) -> None:
        source = (REPO / "server/suite/drive/api/unified.py").read_text(encoding="utf-8")
        self.assertIn('@frappe.whitelist()\ndef quick_view(', source)
        self.assertNotIn('methods=["GET"])\ndef quick_view', source)
        self.assertFalse(payload["can_write"])


if __name__ == "__main__":
    unittest.main()
