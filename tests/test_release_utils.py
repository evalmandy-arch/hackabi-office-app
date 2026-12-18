#!/usr/bin/env python3
"""Unit tests for the release helpers. Run with: python3 -m unittest discover -s tests -v"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from release_utils import (  # noqa: E402
    atomic_write_text,
    build_manifest,
    diff_asset_hashes,
    hash_tree,
    manifest_hash,
    migration_hash,
    migration_paths,
)


class ReleaseUtilsTest(unittest.TestCase):
    def test_hash_tree_is_stable_and_posix_relative(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "nested").mkdir()
            (root / "nested" / "a.js").write_text("a", encoding="utf-8")
            (root / "b.css").write_text("b", encoding="utf-8")
            first = hash_tree(root)
            self.assertEqual(list(first), ["b.css", "nested/a.js"])
            self.assertEqual(first, hash_tree(root))
            (root / "nested" / "a.js").write_text("changed", encoding="utf-8")
            self.assertNotEqual(first, hash_tree(root))

    def test_allowlist_marker_replaces_hash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "build-info.txt").write_text("built: now", encoding="utf-8")
            (root / "index.js").write_text("static", encoding="utf-8")
            hashes = hash_tree(root, allowlist=["build-info.txt"])
            self.assertEqual(hashes["build-info.txt"], "<allowlisted>")
            self.assertNotEqual(hashes["index.js"], "<allowlisted>")

    def test_manifest_hash_ignores_insertion_order(self) -> None:
        self.assertEqual(
            manifest_hash({"a": "1", "b": "2"}),
            manifest_hash({"b": "2", "a": "1"}),
        )

    def test_diff_reports_added_removed_and_changed(self) -> None:
        problems = diff_asset_hashes({"a": "1", "b": "2"}, {"a": "1", "c": "3"})
        self.assertEqual(len(problems), 2)
        self.assertTrue(any("b" in line for line in problems))
        self.assertTrue(any("c" in line for line in problems))

    def test_migration_hash_tracks_patches(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "server" / "suite" / "patches").mkdir(parents=True)
            patch = root / "server" / "suite" / "patches" / "0001-x.py"
            patch.write_text("pass\n", encoding="utf-8")
            self.assertIn("server/suite/patches/0001-x.py", migration_paths(root))
            before = migration_hash(root)
            patch.write_text("pass  # changed\n", encoding="utf-8")
            self.assertNotEqual(before, migration_hash(root))

    def test_atomic_writer_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "release-manifest.json"
            self.assertTrue(atomic_write_text(path, '{"version":"0.1.0"}'))
            self.assertFalse(atomic_write_text(path, '{"version":"0.1.0"}'))
            self.assertTrue(atomic_write_text(path, '{"version":"0.1.1"}'))

    def test_manifest_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manifest = build_manifest(
                version="0.1.0",
                repo_sha="abc123",
                apps_pins={"frappe": {"commit": "def456"}},
                toolchain={"python": "3.14.10"},
                asset_hashes={"index.js": "aaa"},
                image_digests={"app": "sha256:bbb"},
                repo_root=Path(tmp),
                metadata={"source_date_epoch": "123", "github_run_id": "42"},
            )
        self.assertEqual(manifest["schema_version"], 2)
        self.assertEqual(manifest["build"]["source_date_epoch"], "123")
        self.assertEqual(manifest["git_shas"]["repository"], "abc123")
        self.assertEqual(manifest["git_shas"]["apps"]["frappe"], "def456")
        self.assertEqual(manifest["asset_hash"], manifest_hash({"index.js": "aaa"}))
        self.assertEqual(manifest["toolchain"]["python"], "3.14.10")
        self.assertTrue(manifest["built_at"].endswith("Z"))


if __name__ == "__main__":
    unittest.main()
