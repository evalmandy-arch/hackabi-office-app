#!/bin/bash
# Installs the engine-side AI dock into the RUNNING site, both engines, both
# containers that serve /assets.
#
# This is the development path, not the release path: the release path is
# `build-opencalc.sh` / `build-openpresent.sh`, which copy `patches/<engine>/ai/`
# into the derived tree and wire the page, so a rebuilt image already has it.
# Use this when you have changed the dock and do not want to rebuild an engine
# image to see it.
#
#   install-ai-dock.sh                 deploy patches/{opencalc,openpresent}/ai
#   ENGINE_CONTAINERS="a b" ...        override the containers
#
# Idempotent: modules are overwritten, the page tag is added once.
set -euo pipefail
export PATH="/usr/bin:/bin"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PATCHES="$(cd "$HERE/../patches" && pwd)"
BENCH=/home/frappe/frappe-bench
CONT="office-backend-1 office-frontend-1"
TAG='<script type="module" src="./ai/ai_init.mjs"></script>'

CONTAINERS="${ENGINE_CONTAINERS:-$CONT}"

wire_page() {
  # One Python program in the container, so there is no shell quoting around
  # `</body>` and no dependency on sed's dialect.
  docker exec -u 0 "$1" python3 - "$2" "$TAG" <<'PY'
import sys
path, tag = sys.argv[1], sys.argv[2]
page = open(path, encoding="utf-8").read()
if "ai_init.mjs" in page:
    print(f"already wired: {path}")
    raise SystemExit(0)
at = page.rfind("</body>")
if at < 0:
    raise SystemExit(f"{path}: no </body>")
open(path, "w", encoding="utf-8").write(f"{page[:at]}    {tag}\n{page[at:]}")
print(f"wired: {path}")
PY
}

for c in $CONTAINERS; do
  for pair in "xlsx:opencalc:editor.html" "pptx:openpresent:editor.html"; do
    dir=${pair%%:*}; rest=${pair#*:}; eng=${rest%%:*}; page=${rest#*:}
    D="$BENCH/sites/assets/suite/unified/$dir"
    [ -d "$PATCHES/$eng/ai" ] || { echo "$eng: no patches/$eng/ai to deploy" >&2; exit 1; }
    if ! docker exec -u 0 "$c" test -d "$D"; then
      echo "$c: $D missing, skipped"
      continue
    fi
    docker exec -u 0 "$c" mkdir -p "$D/ai"
    # Modules and the stylesheet only: the directory's README is not an asset.
    for f in "$PATCHES/$eng/ai"/*.mjs "$PATCHES/$eng/ai"/*.css; do
      docker cp "$f" "$c:$D/ai/$(basename "$f")"
    done
    wire_page "$c" "$D/$page"
    printf '%s: %s — %s modules\n' "$c" "$dir" "$(docker exec -u 0 "$c" sh -c "ls $D/ai | wc -l")"
  done
done

echo "== page check =="
for c in $CONTAINERS; do
  docker exec -u 0 "$c" sh -c "grep -c 'ai_init.mjs' $BENCH/sites/assets/suite/unified/{xlsx,pptx}/editor.html" | sed "s|^|$c |"
done
