#!/usr/bin/env bash
# Builds the OpenDoc editor (pinned commit + host patches) into the Suite's
# unified static assets: server/suite/public/unified/opendoc/.
#
# Why not their `webapp/build.sh`: their script also builds the whole pages
# site and runs every "committed artifact is fresh" gate. We ship the editor
# only, so this does the two things we need, in order:
#   1. verify the checkout against the pin, apply our patches;
#   2. run their exact `wasm-pack` command (the same CARGO_PROFILE_<..>_OPT_LEVEL=z
#      their script sets, same crate, same features).
# The PDF module (casual-doc-wasm-pdf, imported lazily on first PDF open) is
# deliberately NOT built here: it doubles the build, and M5 owns that decision.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/../suite/public/unified/opendoc"
WORK="${WORK_DIR:-/tmp/opendoc-build}"
export PATH="${BUN_INSTALL:-$HOME/.bun}/bin:$HOME/.cargo/bin:/usr/local/bin:$PATH"

echo "== pin =="
PIN="$(python3 - "$ROOT/upstreams/upstreams.lock.json" <<'PY'
import json, sys
print(json.load(open(sys.argv[1]))["sources"]["opendoc"]["commit"])
PY
)"
echo "opendoc @ $PIN"

echo "== pinned source =="
if [ -n "${SOURCE_DIR:-}" ]; then
  # A tree already fetched. With a `.git` directory the pin is verified exactly.
  echo "using SOURCE_DIR=$SOURCE_DIR"
  if [ -d "$SOURCE_DIR/.git" ]; then
    ACTUAL="$(git -C "$SOURCE_DIR" rev-parse HEAD)"
    [ "$ACTUAL" = "$PIN" ] || { echo "pin mismatch: $ACTUAL != $PIN" >&2; exit 1; }
  else
    echo "SOURCE_DIR has no .git; cannot verify the pin" >&2
    exit 1
  fi
  rm -rf "$WORK"
  mkdir -p "$WORK"
  cp -a "$SOURCE_DIR/." "$WORK/"
else
  # Fetch the exact commit, not the branch tip: `--depth 1` of HEAD is whatever
  # the default branch is today, which is not the pin.
  rm -rf "$WORK"
  mkdir -p "$WORK"
  git -C "$WORK" init --quiet
  git -C "$WORK" remote add origin https://github.com/CasualOffice/opendoc.git
  git -C "$WORK" fetch --quiet --depth 1 origin "$PIN"
  git -C "$WORK" checkout --quiet FETCH_HEAD
  ACTUAL="$(git -C "$WORK" rev-parse HEAD)"
  [ "$ACTUAL" = "$PIN" ] || { echo "pin mismatch: $ACTUAL != $PIN" >&2; exit 1; }
fi

echo "== apply host-IO patch =="
for patch in "$ROOT"/patches/opendoc/*.patch; do
  echo "applying $(basename "$patch")"
  git -C "$WORK" apply --check "$patch"
  git -C "$WORK" apply "$patch"
done
# The build must be the pin plus our patches and nothing else: anything else
# in the tree rides into production silently. The patches' own new files show
# as untracked, so the check compares against the set the patch headers name.
python3 - "$WORK" "$ROOT/patches/opendoc" <<'PY'
import subprocess
import sys
from pathlib import Path

work, patches = Path(sys.argv[1]), Path(sys.argv[2])
expected = set()
for patch in sorted(patches.glob("*.patch")):
    for line in patch.read_bytes().splitlines():
        if not line.startswith(b"diff --git "):
            continue
        parts = line.split()
        for p in (parts[-1], parts[2] if len(parts) > 2 else b""):
            path = p[2:] if p.startswith((b"a/", b"b/")) else p
            if path:
                expected.add(path.decode())

status = subprocess.run(["git", "-C", str(work), "status", "--porcelain", "-uall"],
                        capture_output=True, text=True, check=True).stdout
actual = set()
for line in status.splitlines():
    if not line.strip():
        continue
    path = line[3:]
    if " -> " in path:
        path = path.split(" -> ", 1)[1]
    actual.add(path)

unexpected = sorted(actual - expected)
if unexpected:
    print("build tree carries more than the pin plus our patches:", file=sys.stderr)
    for path in unexpected:
        print(f"  {path}", file=sys.stderr)
    raise SystemExit(1)
print("build tree carries the pin plus only our patches")
PY

echo "== build main wasm engine (release, opt-level=z like upstream) =="
cd "$WORK/webapp"
export CARGO_PROFILE_RELEASE_OPT_LEVEL=z
export CARGO_TARGET_DIR="$WORK/target"
wasm-pack build "$WORK/crates/casual-doc-wasm" \
  --target web \
  --out-dir "$WORK/webapp/pkg" \
  --out-name casual_doc_wasm \
  -- --features web-host-fonts

echo "== assemble served tree =="
rm -rf "$OUT"
mkdir -p "$OUT"
for item in editor.html src dict locales generated assets pkg opendoc-mark.svg plugins icons.fluent.svg; do
  if [ ! -e "$WORK/webapp/$item" ]; then
    echo "missing build output: $item" >&2
    exit 1
  fi
  cp -r "$WORK/webapp/$item" "$OUT/"
done

echo "== precompress the WebAssembly module =="
# nginx has gzip_static on for versioned engine builds: serving this file
# avoids compressing ~28 MB on every cold editor open. -k keeps the original
# for clients that cannot accept gzip.
gzip -9 -k -f "$OUT/pkg/casual_doc_wasm_bg.wasm"

echo "== share provider and Suite host bridge =="
# A share link has no host page behind it: the provider and the identity
# handshake are shipped with the engine and injected here, at build time, so a
# new build is self-contained and a container recreate cannot lose them.
SHARE_PROVIDER="$ROOT/share/share-provider.js"
[ -f "$SHARE_PROVIDER" ] || { echo "missing $SHARE_PROVIDER" >&2; exit 1; }
cp "$SHARE_PROVIDER" "$OUT/share-provider.js"
# The same suiteOffice frame bridge the other two engines carry. OpenDoc keeps
# its in-process session; this only puts that session behind postMessage so all
# three editors are driven by the one host contract.
SUITE_HOST="$ROOT/hosts/opendoc/suite-host.js"
[ -f "$SUITE_HOST" ] || { echo "missing $SUITE_HOST" >&2; exit 1; }
cp "$SUITE_HOST" "$OUT/suite-host.js"
python3 - "$OUT/editor.html" <<'PY'
import sys
from pathlib import Path

path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
for tag in ('<script src="./share-provider.js" defer></script>', '<script src="./suite-host.js" defer></script>'):
    if tag not in text:
        if "</head>" not in text:
            raise SystemExit("editor.html has no </head>")
        text = text.replace("</head>", f"    {tag}\n</head>", 1)
path.write_text(text, encoding="utf-8")
print("   share-provider.js and suite-host.js injected into editor.html")
PY

echo "== chrome parity overlay =="
python3 "$ROOT/scripts/apply-parity.py" opendoc "$OUT" "$ROOT/patches"

echo "== gates =="
test -f "$OUT/editor.html" || { echo "no editor.html" >&2; exit 1; }
test -f "$OUT/pkg/casual_doc_wasm_bg.wasm" || { echo "no wasm module" >&2; exit 1; }
test -f "$OUT/pkg/casual_doc_wasm_bg.wasm.gz" || { echo "no precompressed wasm module" >&2; exit 1; }
test -f "$OUT/src/main.js" || { echo "no main.js" >&2; exit 1; }
grep -q 'share-provider.js' "$OUT/editor.html" || { echo "share provider not injected" >&2; exit 1; }
grep -q 'suite-host.js' "$OUT/editor.html" || { echo "Suite host bridge not injected" >&2; exit 1; }
# The PDF module is not built on purpose; if the wasm got built anyway, drop it.
rm -rf "$OUT/pkg-pdf"
# Stamp provenance next to the bundle.
{
  echo "source: https://github.com/CasualOffice/opendoc"
  echo "commit: $PIN"
  echo "patches: $(ls "$ROOT"/patches/opendoc/*.patch | xargs -n1 basename | tr '\n' ' ')"
  echo "built: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
} > "$OUT/build-info.txt"
cat "$OUT/build-info.txt"

echo "== result =="
du -sh "$OUT"
find "$OUT" -type f | wc -l
echo "OPENDOC BUILD OK"
