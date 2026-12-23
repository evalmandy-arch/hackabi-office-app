#!/usr/bin/env python3
"""Small, dependency-free helpers for the reproducible release pipeline.

Every function here is pure except the two writers, which are atomic and
idempotent (they only replace a file when its bytes differ). The scripts in
this directory call these helpers; the tests in tests/test_release_utils.py
pin their behaviour without needing Docker, Frappe or network access.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Mapping

CONTENT_HASH = "sha256"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def hash_tree(root: Path, allowlist: Iterable[str] = ()) -> dict[str, str]:
    """Return {relative path: sha256} for every regular file under root.

    Paths are POSIX-style relative paths so the result is identical on Linux,
    macOS and Windows. Files listed in ``allowlist`` are recorded with the
    literal ``<allowlisted>`` marker instead of a hash: they are known to be
    non-deterministic (for example build-info.txt with a UTC timestamp).
    """
    ignored = set(allowlist)
    result: dict[str, str] = {}
    for directory, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for filename in sorted(filenames):
            absolute = Path(directory) / filename
            relative = absolute.relative_to(root).as_posix()
            if relative in ignored:
                result[relative] = "<allowlisted>"
            elif absolute.is_file():
                result[relative] = sha256_file(absolute)
    return dict(sorted(result.items()))


def manifest_hash(asset_hashes: Mapping[str, str]) -> str:
    """One stable digest for an entire tree, independent of file order."""
    payload = json.dumps(asset_hashes, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _is_migration_file(relative: Path) -> bool:
    """True for Frappe schema-changing files: patches.txt, anything under a
    patches/ or migrations/ directory, or a patch*.py module."""
    name = relative.name
    if name == "patches.txt":
        return True
    if not name.endswith(".py"):
        return False
    parts = relative.parts
    return "migrations" in parts or "patches" in parts or name.startswith("patch")


def migration_paths(repo_root: Path) -> list[str]:
    """Frappe schema-changing files whose content must be tracked in a release.

    Walks once and prunes heavy directories (node_modules, .git, virtualenvs,
    build output) instead of globbing them and filtering afterwards: a glob
    over node_modules visits hundreds of thousands of files for nothing.
    """
    pruned = {".git", "node_modules", "__pycache__", "dist", "dist-suite", "dist-editors", ".venv", "env"}
    found: list[str] = []
    for directory, dirnames, filenames in os.walk(repo_root):
        dirnames[:] = sorted(d for d in dirnames if d not in pruned)
        for filename in sorted(filenames):
            relative = (Path(directory) / filename).relative_to(repo_root)
            if _is_migration_file(relative):
                found.append(relative.as_posix())
    return found


def migration_hash(repo_root: Path) -> str:
    payload = {path: sha256_file(repo_root / path) for path in migration_paths(repo_root)}
    return manifest_hash(payload)


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def atomic_write_text(path: Path, text: str) -> bool:
    """Write only when content differs. Returns True if the file changed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)
    return True


def build_manifest(
    *,
    version: str,
    repo_sha: str,
    apps_pins: Mapping[str, object],
    toolchain: Mapping[str, object],
    asset_hashes: Mapping[str, str],
    image_digests: Mapping[str, str],
    repo_root: Path,
    metadata: Mapping[str, object] | None = None,
) -> dict:
    """Compose the release manifest. Build time is intentionally the only
    field that changes between two clean builds of the same source."""
    return {
        "schema_version": 2,
        "version": version,
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "build": dict(metadata or {}),
        "content_hash_algorithm": CONTENT_HASH,
        "git_shas": {
            "repository": repo_sha,
            "apps": {
                name: pin.get("commit") if isinstance(pin, Mapping) else pin
                for name, pin in apps_pins.items()
            },
        },
        "toolchain": dict(toolchain),
        "image_digests": dict(sorted(image_digests.items())),
        "asset_hash": manifest_hash(asset_hashes),
        "asset_count": len(asset_hashes),
        "migration_hash": migration_hash(repo_root),
    }


def diff_asset_hashes(
    first: Mapping[str, str], second: Mapping[str, str]
) -> list[str]:
    """Human-readable differences between two asset-hash maps. Empty means equal."""
    problems: list[str] = []
    for path in sorted(set(first) | set(second)):
        before = first.get(path)
        after = second.get(path)
        if before != after:
            problems.append(f"{path}: {before!r} -> {after!r}")
    return problems


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    tree = sub.add_parser("hash-tree", help="write a stable SHA-256 map of a directory")
    tree.add_argument("root", type=Path)
    tree.add_argument("--out", required=True, type=Path)
    tree.add_argument("--allowlist", default="", help="comma-separated relative paths")

    migration = sub.add_parser("migration-hash", help="print the Frappe migration hash")
    migration.add_argument("root", type=Path)

    manifest = sub.add_parser("manifest", help="write a release manifest")
    manifest.add_argument("--version", required=True)
    manifest.add_argument("--repo-sha", required=True)
    manifest.add_argument("--apps-json", required=True, type=Path)
    manifest.add_argument("--asset-hashes", required=True, type=Path)
    manifest.add_argument("--image-digests", required=True, type=Path)
    manifest.add_argument("--out", required=True, type=Path)
    manifest.add_argument("--repo-root", required=True, type=Path)
    manifest.add_argument("--metadata-json", type=Path)

    args = parser.parse_args(argv)
    if args.command == "manifest":
        apps = load_json(args.apps_json)
        result = build_manifest(
            version=args.version,
            repo_sha=args.repo_sha,
            apps_pins=apps["apps"],
            toolchain=apps["toolchain"],
            asset_hashes=load_json(args.asset_hashes),
            image_digests=load_json(args.image_digests),
            repo_root=args.repo_root,
            metadata=load_json(args.metadata_json) if args.metadata_json else None,
        )
        changed = atomic_write_text(
            args.out, json.dumps(result, indent=2, sort_keys=True) + "\n"
        )
        print(f"release manifest: {args.out} ({'updated' if changed else 'unchanged'})")
        return 0
    if args.command == "hash-tree":
        allowlist = [item for item in args.allowlist.split(",") if item]
        hashes = hash_tree(args.root, allowlist)
        atomic_write_text(args.out, json.dumps(hashes, indent=2, sort_keys=True) + "\n")
        print(f"hashed {len(hashes)} files -> {args.out}")
        return 0
    if args.command == "migration-hash":
        print(migration_hash(args.root))
        return 0
    return 1


if __name__ == "__main__":  # pragma: no cover - exercised through the shell scripts
    raise SystemExit(main())
