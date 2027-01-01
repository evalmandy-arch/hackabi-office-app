#!/usr/bin/env python3
"""Baked nginx template serves precompressed static assets for the SPA."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "server"))

import image_setup  # noqa: E402

FRESH_TEMPLATE = """\tserver {
\t\tlocation /assets {
\t\t\ttry_files $uri =404;
\t\t}
\t\tlocation /socket.io {
\t\t\tproxy_pass http://backend;
\t\t}
\t\tgzip_types text/plain text/css text/x-component;
\t}
"""


class ImageSetupStaticCompressionTest(unittest.TestCase):
    def test_nginx_template_enables_static_gzip_for_spa_assets(self) -> None:
        text = (REPO / "server/image_setup.py").read_text(encoding="utf-8")
        cache = text.split("CACHE_LOCATION = ", 1)[1].split('"""', 2)[1]
        self.assertIn("gzip_static on;", cache)
        self.assertIn("application/wasm", text)

    def test_fresh_and_upgraded_templates_get_both_cache_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            template = Path(tmp) / "frappe.conf.template"
            conf = Path(tmp) / "frappe.conf"
            teams = Path(tmp) / "g.html"
            template.write_text(FRESH_TEMPLATE, encoding="utf-8")
            teams.write_text("<head></head>", encoding="utf-8")
            with mock.patch.object(image_setup, "NGINX_TEMPLATE", template), mock.patch.object(
                image_setup, "NGINX_CONF", conf
            ), mock.patch.object(image_setup, "TEAMS_PAGE", teams):
                image_setup.patch_nginx()
                fresh = template.read_text(encoding="utf-8")
                self.assertIn("# Vite emits content-hashed names", fresh)
                self.assertIn("# Engine ES modules: same build-id cache", fresh)
                self.assertEqual(fresh.count("gzip_static on;"), 3)
                image_setup.patch_nginx()
                self.assertEqual(template.read_text(encoding="utf-8"), fresh)

                # Upgrade path: engine blocks already exist, SPA block does not.
                upgraded = fresh.replace(image_setup.CACHE_LOCATION, "\n", 1)
                self.assertIn("# Engine ES modules: same build-id cache", upgraded)
                self.assertNotIn("# Vite emits content-hashed names", upgraded)
                template.write_text(upgraded, encoding="utf-8")
                image_setup.patch_nginx()
                after = template.read_text(encoding="utf-8")
                self.assertIn("# Vite emits content-hashed names", after)
                self.assertIn("# Engine ES modules: same build-id cache", after)


if __name__ == "__main__":
    unittest.main()
