#!/usr/bin/env python3
"""Image build precompresses hashed SPA assets for `gzip_static on`."""

from __future__ import annotations

import gzip
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "server"))

from precompress_spa import precompress  # noqa: E402


class PrecompressSpaTest(unittest.TestCase):
    def test_writes_deterministic_gzip_only_for_text_assets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            js = root / "index-12345678.js"
            js.write_bytes(b"console.log('home office');" * 200)
            skip = root / "logo.png"
            skip.write_bytes(b"\x89PNG" * 300)
            count = precompress(root)
            self.assertEqual(count, 1)
            gz = Path(str(js) + ".gz")
            self.assertTrue(gz.is_file())
            self.assertEqual(gzip.decompress(gz.read_bytes()), js.read_bytes())
            with gz.open("rb") as raw, gzip.GzipFile(fileobj=raw) as reader:
                self.assertEqual(reader.read(), js.read_bytes())
                self.assertEqual(reader.mtime, 0)
            self.assertFalse(Path(str(skip) + ".gz").exists())
            self.assertEqual(precompress(root), 0)


class DockerfileWiringTest(unittest.TestCase):
    def test_post_build_steps_run_after_bench_build(self) -> None:
        text = (REPO / "server/Dockerfile").read_text(encoding="utf-8")
        build = text.index("bench build")
        preloads = text.index("patch_suite_preloads.py", build)
        compress = text.index("precompress_spa.py", build)
        self.assertGreater(preloads, build)
        self.assertGreater(compress, build)
        apply = (REPO / "server/customizations/apply_customizations.sh").read_text(encoding="utf-8")
        self.assertNotIn("patch_suite_preloads.py", apply)


if __name__ == "__main__":
    unittest.main()
