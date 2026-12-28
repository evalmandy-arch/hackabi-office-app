#!/usr/bin/env bash
# Builds the OpenCalc spreadsheet engine (pinned commit) into the
# Suite's unified static assets: server/suite/public/unified/xlsx/.
#
# Unlike OpenDoc, OpenCalc needs no host-I/O patch: it ships an embeddable
# custom element (`<opencalc-sheet>`) whose API already covers open, save,
# events, access and command policy (webapp/embed.d.ts). Patches under
# `patches/opencalc/` still ride along for the seams the element does not
# expose: the retained-part rewriter that used to append a second `<dc:creator>`
# to `docProps/core.xml`, and the host Save/link-Share wiring. The engine tree
# itself is never edited in place.
#
# What this script does, and nothing else:
#   1. verify the checkout against upstreams/upstreams.lock.json;
#   2. apply patches;
#   3. run upstream's own `wasm-pack` command (webapp/README.md);
#   4. assemble the tree the element expects — everything flat beside `embed.js`
#      — and drop the marketing site, which is not part of the editor;
#   5. stamp provenance next to it.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/../suite/public/unified/xlsx"
WORK="${WORK_DIR:-/tmp/opencalc-build}"
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.wasm-pack:/usr/local/bin:$PATH"

PIN="$(python3 - "$ROOT/upstreams/upstreams.lock.json" <<'PY'
import json, sys
print(json.load(open(sys.argv[1]))["sources"]["opencalc"]["commit"])
PY
)"

echo "== pin =="
echo "opencalc @ $PIN"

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
  git -C "$WORK" remote add origin https://github.com/CasualOffice/opencalc.git
  git -C "$WORK" fetch --quiet --depth 1 origin "$PIN"
  git -C "$WORK" checkout --quiet FETCH_HEAD
  ACTUAL="$(git -C "$WORK" rev-parse HEAD)"
  [ "$ACTUAL" = "$PIN" ] || { echo "pin mismatch: $ACTUAL != $PIN" >&2; exit 1; }
fi

echo "== apply patches =="
for patch in "$ROOT"/patches/opencalc/*.patch; do
  [ -e "$patch" ] || continue
  echo "applying $(basename "$patch")"
  git -C "$WORK" apply --check "$patch"
  git -C "$WORK" apply "$patch"
done
# The build must be the pin plus our patches and nothing else: anything else
# in the tree rides into production silently. The patches' own new files show
# as untracked, so the check compares against the set the patch headers name.
python3 - "$WORK" "$ROOT/patches/opencalc" <<'PY'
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
print("build tree carries the pin plus only its patches")
PY

echo "== build wasm engine (release, target web) =="
cd "$WORK"
wasm-pack build crates/casual-calc-wasm \
  --release \
  --target web \
  --out-dir "$WORK/webapp/pkg"

echo "== assemble served tree =="
rm -rf "$OUT"
mkdir -p "$OUT"
# Everything the element resolves is relative to `embed.js`, so the tree is
# flat: markup, stylesheets, modules, fonts and the wasm package all together.
cp -r "$WORK/webapp/." "$OUT/"
# The engine fetches `editor.html` for its markup (embed.js `bodyOf`), so that
# file stays. The site around the editor does not: it is a marketing page, it
# has no business being served from the product origin, and `index.html` would
# be the one page on this path a browser might open by accident.
rm -f "$OUT"/index.html "$OUT"/docs.html "$OUT"/deploy.html \
      "$OUT"/download.html "$OUT"/embed.html "$OUT"/site.js "$OUT"/style.css

echo "== precompress the WebAssembly module =="
# nginx serves *.wasm.gz with gzip_static for versioned engine builds; without
# it a cold Sheets open compresses and ships ~9 MB on every request.
gzip -9 -k -f "$OUT/pkg/casual_calc_wasm_bg.wasm"

echo "== host pages =="
# `suite.html` is the element arrangement: Suite draws the chrome and the frame
# is only the grid. `editor.html` (upstream's own page) is the full arrangement
# Slides already uses; `editor-host.js` is its half of the same contract and is
# what lets the engine-side AI dock and presence work behind the Sheets route.
cp "$ROOT/hosts/opencalc/suite.html" "$OUT/suite.html"
cp "$ROOT/hosts/opencalc/suite-host.js" "$OUT/suite-host.js"
cp "$ROOT/hosts/opencalc/editor-host.js" "$OUT/editor-host.js"
python3 - "$OUT/editor.html" <<'PY'
import sys
from pathlib import Path

path = Path(sys.argv[1])
tag = '<script src="./editor-host.js" defer></script>'
text = path.read_text(encoding="utf-8")
if tag not in text:
    if "</head>" not in text:
        raise SystemExit("editor.html has no </head>")
    # A deferred classic script, before the module entry: the bridge only
    # touches `window` and polls for `window.opencalcEditor`, which the engine
    # assigns when its boot finishes. It is inert when the page is not framed,
    # so `embed.js` reading this file for markup is unaffected.
    text = text.replace("</head>", f"    {tag}\n</head>", 1)
    path.write_text(text, encoding="utf-8")
print("   editor-host.js injected into editor.html")
PY

# 2. Stop the engine chrome from giving up after 5s: on a cold boot (wasm
# fetched fresh, e.g. a fresh container) boot can take longer, and the
# hard-stop "command layer never appeared" leaves the frame with no ribbon,
# no QAT Save and no Share at all. 40x the poll budget (≈4000 tries x 25 ms ≈
# 100 s) hides the same failure behind a wait nobody reaches.
python3 - "$OUT/editor.html" <<'PY'
import sys
from pathlib import Path

path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
old = "if (++tries > 200)"
if old not in text:
    raise SystemExit("editor.html does not carry the expected 200-try ribbon wait")
text = text.replace(old, "if (++tries > 4000)", 1)
path.write_text(text, encoding="utf-8")
print("   ribbon wait extended to 4000 tries (~100s)")
PY

echo "== chrome parity overlay =="
python3 "$ROOT/scripts/apply-parity.py" xlsx "$OUT" "$ROOT/patches"

echo "== AI dock =="
# Engine-side AI, beside the engine and mounted by one tag: the platform copied
# from OpenDoc (`ai_provider*`, `ai_settings`, `ai_edit_mode`, `i18n`) plus this
# engine's adapter, panel, stylesheet and catalogue. `patches/opencalc/ai/` is
# the source of truth; it is copied in here because `$OUT` was just wiped.
# Only what the page loads: the directory's own README is not an asset.
mkdir -p "$OUT/ai"
cp "$ROOT/patches/opencalc/ai/"*.mjs "$ROOT/patches/opencalc/ai/"*.css "$OUT/ai/"
python3 "$ROOT/scripts/wire-ai-dock.py" "$OUT/editor.html"

echo "== gates =="
for required in \
  editor.html editor.js editor.core.js embed.js suite.html suite-host.js editor-host.js \
  editor.css ribbon.css ribbon.tokens.css pkg/casual_calc_wasm.js \
  pkg/casual_calc_wasm_bg.wasm pkg/casual_calc_wasm_bg.wasm.gz fonts \
  ai/ai_init.mjs ai/ai_panel.mjs ai/ai_adapter.mjs ai/ai_dock.css
do
  [ -e "$OUT/$required" ] || { echo "missing build output: $required" >&2; exit 1; }
done
grep -q 'suite-host.js' "$OUT/suite.html" || { echo "suite.html does not load suite-host.js" >&2; exit 1; }
grep -q 'editor-host.js' "$OUT/editor.html" || { echo "editor.html does not load editor-host.js" >&2; exit 1; }
grep -q 'ai/ai_init.mjs' "$OUT/editor.html" || { echo "editor.html does not mount the AI dock" >&2; exit 1; }
test -d "$OUT/pkg" || { echo "no pkg" >&2; exit 1; }

{
  echo "source: https://github.com/CasualOffice/opencalc"
  echo "commit: $PIN"
  echo "patches: $(ls "$ROOT"/patches/opencalc/*.patch 2>/dev/null | xargs -n1 basename | paste -sd ', ' - 2>/dev/null || echo none) (hosts/opencalc, patches/opencalc, patches/opencalc/ai)"
  echo "built: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
} > "$OUT/build-info.txt"
cat "$OUT/build-info.txt"

echo "== result =="
du -sh "$OUT"
find "$OUT" -type f | wc -l
echo "OPENCALC BUILD OK"
