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
# share provider. One patch (`patches/openpresent/`) makes File ▸ Options open
# the shared Settings dialog; everything else in the upstream tree is untouched:
# the hooks were built to be filled by a host.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/../suite/public/unified/pptx"
WORK="${WORK_DIR:-/tmp/openpresent-build}"
export PATH="$HOME/.cargo/bin:$HOME/.wasm-pack:/usr/local/bin:$PATH"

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
# The deck engine's own tree is not edited: the host seam is a patch, as
# OpenCalc's is, so the pin stays the pin and the patch is reviewable on its own.
for patch in "$ROOT"/patches/openpresent/*.patch; do
  [ -e "$patch" ] || continue
  echo "applying $(basename "$patch")"
  git -C "$WORK" apply --check "$patch"
  git -C "$WORK" apply "$patch"
done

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

echo "== AI dock =="
# Engine-side AI, beside the engine and mounted by one tag (see
# build-opencalc.sh). The stylesheet is a `<link>`, not an injected `<style>`:
# this engine sends `Content-Security-Policy: style-src 'self'`. Only what the
# page loads: the directory's own README is not an asset.
mkdir -p "$OUT/ai"
cp "$ROOT/patches/openpresent/ai/"*.mjs "$ROOT/patches/openpresent/ai/"*.css "$OUT/ai/"
python3 "$ROOT/scripts/wire-ai-dock.py" "$OUT/editor.html"

echo "== settings =="
# The one Settings dialog all three editors share; this is the deck adapter.
mkdir -p "$OUT/settings"
cp "$ROOT/hosts/settings/"*.mjs "$ROOT/hosts/settings/"*.css "$OUT/settings/"
python3 - "$OUT/editor.html" <<'PY'
import sys
from pathlib import Path

path = Path(sys.argv[1])
tag = '<script type="module" src="./settings/openpresent.mjs"></script>'
text = path.read_text(encoding="utf-8")
if tag not in text:
    if "</body>" not in text:
        raise SystemExit("editor.html has no </body>")
    text = text.replace("</body>", f"  {tag}\n</body>", 1)
    path.write_text(text, encoding="utf-8")
print("   settings/openpresent.mjs injected into editor.html")
PY

echo "== gates =="
for required in \
  editor.html editor.js editor.core.js suite-host.js presenter.html \
  editor.css ribbon.css pkg/casual_slide_wasm.js pkg/casual_slide_wasm_bg.wasm fonts \
  ai/ai_init.mjs ai/ai_panel.mjs ai/ai_adapter.mjs ai/ai_dock.css \
  settings/settings.mjs settings/openpresent.mjs settings/settings.css
do
  [ -e "$OUT/$required" ] || { echo "missing build output: $required" >&2; exit 1; }
done
grep -q 'suite-host.js' "$OUT/editor.html" || { echo "editor.html does not load suite-host.js" >&2; exit 1; }
grep -q 'ai/ai_init.mjs' "$OUT/editor.html" || { echo "editor.html does not mount the AI dock" >&2; exit 1; }
grep -q 'settings/openpresent.mjs' "$OUT/editor.html" || { echo "editor.html does not mount the Settings dialog" >&2; exit 1; }

{
  echo "source: https://github.com/CasualOffice/openpresent"
  echo "commit: $PIN"
  echo "patches: $(ls "$ROOT"/patches/openpresent/*.patch 2>/dev/null | xargs -n1 basename | paste -sd ', ' - 2>/dev/null || echo none) (desktop hook, hosts/openpresent, hosts/settings, patches/openpresent/ai)"
  echo "built: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
} > "$OUT/build-info.txt"
cat "$OUT/build-info.txt"

echo "== result =="
du -sh "$OUT"
find "$OUT" -type f | wc -l
echo "OPENPRESENT BUILD OK"
