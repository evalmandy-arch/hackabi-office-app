#!/usr/bin/env bash
# Builds the OpenPresent deck engine (pinned commit) into the
# Suite's unified static assets: server/suite/public/unified/pptx/.
#
# OpenPresent is an editor page, not an element, but it already has the seam its
# own desktop shell uses (webapp/README.md §"In the desktop app"):
#
#   window.__openpresentNative.open() / .save(bytes, ext, name)
#   globalThis.openpresentEditor { openDeck, newDeck, runCommand }
#
# So the bridge is a script injected into its `editor.html` at build time
# (`hosts/openpresent/suite-host.js`), exactly as `build-opendoc.sh` injects a
# share provider. Everything in the upstream tree is untouched: the hooks were
# built to be filled by a host.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/../suite/public/unified/pptx"
WORK="${WORK_DIR:-/tmp/openpresent-build}"
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.wasm-pack:/usr/local/bin:$PATH"

PIN="$(python3 - "$ROOT/upstreams/upstreams.lock.json" <<'PY'
import json, sys
print(json.load(open(sys.argv[1]))["sources"]["openpresent"]["commit"])
PY
)"

echo "== pin =="
echo "openpresent @ $PIN"

echo "== source =="
if [ -n "${SOURCE_DIR:-}" ]; then
  # A tree already fetched. With a `.git` directory the pin is verified exactly;
  # without one (a codeload tarball) the pin is verified by the tree's provenance
  # having been checked by the caller, and the basename is checked as a sanity
  # net. The tree is copied rather than built in place so the source stays
  # read-only for the caller.
  echo "using SOURCE_DIR=$SOURCE_DIR"
  if [ -d "$SOURCE_DIR/.git" ]; then
    ACTUAL="$(git -C "$SOURCE_DIR" rev-parse HEAD)"
    [ "$ACTUAL" = "$PIN" ] || { echo "pin mismatch: $ACTUAL != $PIN" >&2; exit 1; }
  else
    case "$(basename "$SOURCE_DIR")" in
      *"${PIN:0:12}"*) ;;
      *) echo "SOURCE_DIR basename does not contain the pin $PIN" >&2; exit 1 ;;
    esac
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
  git -C "$WORK" remote add origin https://github.com/CasualOffice/openpresent.git
  git -C "$WORK" fetch --quiet --depth 1 origin "$PIN"
  git -C "$WORK" checkout --quiet FETCH_HEAD
  ACTUAL="$(git -C "$WORK" rev-parse HEAD)"
  [ "$ACTUAL" = "$PIN" ] || { echo "pin mismatch: $ACTUAL != $PIN" >&2; exit 1; }
fi

echo "== apply host patches =="
# OpenPresent carries no source patch at this pin: the tree is exactly the
# commit. The loop exists so a future host seam can ride as a patch without
# editing the script; the provenance check below then verifies against it.
for patch in "$ROOT"/patches/openpresent/*.patch; do
  [ -e "$patch" ] || continue
  echo "applying $(basename "$patch")"
  git -C "$WORK" apply --check "$patch"
  git -C "$WORK" apply "$patch"
done
# The build must be the pin plus our patches and nothing else: anything else
# in the tree rides into production silently. The patches' own new files show
# as untracked, so the check compares against the set the patch headers name.
python3 - "$WORK" "$ROOT/patches/openpresent" <<'PY'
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

echo "== build wasm engine (release, target web) =="
cd "$WORK"
wasm-pack build crates/casual-slide-wasm \
  --release \
  --target web \
  --out-dir "$WORK/webapp/pkg"

echo "== assemble served tree =="
rm -rf "$OUT"
mkdir -p "$OUT"
cp -r "$WORK/webapp/." "$OUT/"
# The editor, its presenter window and the open button stay. The site around
# them does not: a marketing page on the product origin is one more thing to
# keep safe, and `index.html` would shadow the Suite route.
rm -f "$OUT"/index.html "$OUT"/docs.html "$OUT"/deploy.html \
      "$OUT"/download.html "$OUT"/site.js "$OUT"/style.css

echo "== precompress the WebAssembly module =="
# nginx serves *.wasm.gz with gzip_static for versioned engine builds; a cold
# Slides open otherwise recompresses ~21 MB on every request.
gzip -9 -k -f "$OUT/pkg/casual_slide_wasm_bg.wasm"

echo "== host bridge =="
cp "$ROOT/hosts/openpresent/suite-host.js" "$OUT/suite-host.js"
python3 - "$OUT/editor.html" <<'PY'
import sys
from pathlib import Path

path = Path(sys.argv[1])
tag = '<script src="./suite-host.js" defer></script>'
text = path.read_text(encoding="utf-8")
if tag not in text:
    if "</head>" not in text:
        raise SystemExit("editor.html has no </head>")
    # After the stylesheets and before the module entry: a deferred classic
    # script, so it runs after the module graph has had its turn and can only
    # ever see the hooks the editor installed.
    text = text.replace("</head>", f"    {tag}\n</head>", 1)
    path.write_text(text, encoding="utf-8")
print("   suite-host.js injected into editor.html")
PY

echo "== chrome parity overlay =="
python3 "$ROOT/scripts/apply-parity.py" pptx "$OUT" "$ROOT/patches"

echo "== AI dock =="
# Engine-side AI, beside the engine and mounted by one tag (see
# build-opencalc.sh). The stylesheet is a `<link>`, not an injected `<style>`:
# this engine sends `Content-Security-Policy: style-src 'self'`. Only what the
# page loads: the directory's own README is not an asset.
mkdir -p "$OUT/ai"
cp "$ROOT/patches/openpresent/ai/"*.mjs "$ROOT/patches/openpresent/ai/"*.css "$OUT/ai/"
python3 "$ROOT/scripts/wire-ai-dock.py" "$OUT/editor.html"

echo "== gates =="
for required in \
  editor.html editor.js editor.core.js suite-host.js presenter.html \
  editor.css ribbon.css pkg/casual_slide_wasm.js pkg/casual_slide_wasm_bg.wasm \
  pkg/casual_slide_wasm_bg.wasm.gz fonts \
  ai/ai_init.mjs ai/ai_panel.mjs ai/ai_adapter.mjs ai/ai_dock.css
do
  [ -e "$OUT/$required" ] || { echo "missing build output: $required" >&2; exit 1; }
done
grep -q 'suite-host.js' "$OUT/editor.html" || { echo "editor.html does not load suite-host.js" >&2; exit 1; }
grep -q 'ai/ai_init.mjs' "$OUT/editor.html" || { echo "editor.html does not mount the AI dock" >&2; exit 1; }

{
  echo "source: https://github.com/CasualOffice/openpresent"
  echo "commit: $PIN"
  echo "patches: $(ls "$ROOT"/patches/openpresent/*.patch 2>/dev/null | xargs -n1 basename | paste -sd ', ' - 2>/dev/null || echo none) (desktop hook, hosts/openpresent, patches/openpresent/ai)"
  echo "built: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
} > "$OUT/build-info.txt"
cat "$OUT/build-info.txt"

echo "== result =="
du -sh "$OUT"
find "$OUT" -type f | wc -l
echo "OPENPRESENT BUILD OK"
