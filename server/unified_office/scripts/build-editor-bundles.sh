#!/usr/bin/env bash
# Builds the isolated editor bundles from pinned upstream sources.
#
# Usage: scripts/build-editor-bundles.sh [all|docx|sheets|slides]
#
# The pinned commits come from upstreams/upstreams.lock.json; this script never
# follows a moving branch and fails if the checkout does not match the pin.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET="${1:-all}"
UPSTREAMS="$ROOT/upstreams"
OUT="$ROOT/../suite/public/unified"
export PATH="${BUN_INSTALL:-$HOME/.bun}/bin:$PATH"

pin() {
  python3 - "$ROOT/upstreams/upstreams.lock.json" "$1" <<'PY'
import json, sys
lock = json.load(open(sys.argv[1]))
entry = lock["sources"].get(sys.argv[2])
if not entry or not entry.get("commit"):
    raise SystemExit(f"no exact pin for {sys.argv[2]}")
print(entry["commit"])
PY
}

source_url() {
  python3 - "$ROOT/upstreams/sources.json" "$1" <<'PY'
import json, sys
for item in json.load(open(sys.argv[1]))["sources"]:
    if item["name"] == sys.argv[2]:
        print(item["url"])
        break
else:
    raise SystemExit(f"no source entry for {sys.argv[2]}")
PY
}

checkout_pinned() {
  local name="$1" url sha dest
  url="$(source_url "$name")"
  sha="$(pin "$name")"
  dest="$UPSTREAMS/$name"
  if [ ! -d "$dest/.git" ]; then
    mkdir -p "$UPSTREAMS"
    git clone --filter=blob:none --quiet "$url" "$dest"
  fi
  git -C "$dest" fetch --quiet origin "$sha"
  git -C "$dest" checkout --quiet --detach "$sha"
  git -C "$dest" -c url.https://github.com/.insteadOf=git@github.com: \
    submodule update --init --recursive --depth 1 >/dev/null
  local actual
  actual="$(git -C "$dest" rev-parse HEAD)"
  [ "$actual" = "$sha" ] || { echo "pin mismatch for $name: $actual != $sha" >&2; exit 1; }
  echo "source $name @ $actual"
}

build_docx() {
  checkout_pinned casual-docs
  local docs="$UPSTREAMS/casual-docs/docx-editor"
  ( cd "$docs" && bun install --frozen-lockfile && \
    bun run --filter '@eigenpal/docx-core' build && \
    bun run --filter '@casualoffice/docs' build )
  [ -f "$docs/packages/react/dist/index.mjs" ] || {
    echo "casual docs build produced no dist/index.mjs" >&2
    exit 13
  }
  build_host_bundle docx
}

# Builds one host bundle (editors/<id>) into suite/public/unified/<id>.
# Bun is used for install because the host depends on the upstream package by
# path and Bun resolves its ProseMirror peer graph in one pass.
build_host_bundle() {
  local id="$1" dir="$ROOT/editors/$1" out="$OUT/$1"
  if [ ! -f "$dir/package.json" ]; then
    echo "host bundle for $id not written yet; source pinned only"
    return 0
  fi
  ( cd "$dir" && bun install && bun run build )
  [ -f "$out/editor.js" ] || { echo "host bundle $id produced no editor.js" >&2; exit 14; }
  echo "bundle $id -> $out/editor.js ($(du -h "$out/editor.js" | cut -f1))"
}

build_sheets() {
  checkout_pinned casual-sheets
  build_host_bundle sheets
}

build_slides() {
  checkout_pinned casual-slides
  build_host_bundle slides
}

mkdir -p "$OUT"
case "$TARGET" in
  docx) build_docx ;;
  sheets) build_sheets ;;
  slides) build_slides ;;
  all)
    build_docx
    build_sheets
    build_slides
    ;;
  *) echo "usage: $0 [all|docx|sheets|slides]" >&2; exit 2 ;;
esac

echo "bundles under $OUT:"
find "$OUT" -maxdepth 2 -name '*.js' -o -maxdepth 2 -name '*.css' | sort
