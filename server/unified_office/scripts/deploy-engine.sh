#!/bin/bash
# Installs one Suite Office engine into the running site (both containers).
#
#   deploy-engine.sh <xlsx|pptx|opendoc> <engine.tgz>
#
# The layout is OpenDoc's, for the same reason it was chosen there:
#
#   <assets>/suite/unified/<engine>/<build>/suite.html | editor.html
#   <assets>/suite/unified/<engine>/<build>/pkg/*.wasm
#   <assets>/suite/unified/<engine>/current.json     {"build":"<build>", ...}
#
# The build id is in every URL, so a new build is a new URL. A fixed path cannot
# be repaired once a browser has cached it — the first OpenDoc deploy served
# `.mjs` as `application/octet-stream` and every profile that had visited it
# kept the stored response. The host reads `current.json` with `no-store` and
# mounts the build it names (`frontend/src/utils/officeEngine.ts`).
#
# env: KEEP=1                     how many builds to keep (1 = current only)
#      ENGINE_BUILD=x             force a build id instead of the tarball hash
#      ENGINE_CONTAINERS="a b"    containers that serve /assets
set -u
export PATH="/usr/bin:/bin"

BENCH=/home/frappe/frappe-bench
ASSETS=$BENCH/sites/assets
ENGINE="${1:-}"
TARBALL="${2:-}"
KEEP="${KEEP:-1}"
CONTAINERS="${ENGINE_CONTAINERS:-office-backend-1 office-frontend-1}"

case "$ENGINE" in
  xlsx) PAGE=suite.html;   WASM=pkg/casual_calc_wasm_bg.wasm;  UPLOAD=/root/opencalc-upload;   BUILDER=build-opencalc.sh ;;
  pptx) PAGE=editor.html;  WASM=pkg/casual_slide_wasm_bg.wasm; UPLOAD=/root/openpresent-upload; BUILDER=build-openpresent.sh ;;
  opendoc) PAGE=editor.html; WASM=pkg/casual_doc_wasm_bg.wasm;  UPLOAD=/root/opendoc-upload;   BUILDER=build-opendoc.sh ;;
  *) echo "usage: $0 <xlsx|pptx|opendoc> <engine.tgz>" >&2; exit 2 ;;
esac

SUITE=$ASSETS/suite/unified/$ENGINE
[ -n "$TARBALL" ] && [ -f "$TARBALL" ] || { echo "usage: $0 $ENGINE <engine.tgz>"; exit 2; }

BUILD="${ENGINE_BUILD:-$(sha256sum "$TARBALL" | cut -c1-12)}"
echo "== unpack =="
rm -rf "$UPLOAD" && mkdir -p "$UPLOAD"
tar xzf "$TARBALL" -C "$UPLOAD"
ROOT=$(find "$UPLOAD" -mindepth 1 -maxdepth 1 -type d | head -1)
[ -n "$ROOT" ] || { echo "tarball has no top-level directory"; exit 1; }

FILES=$(find "$ROOT" -type f | wc -l)
WASM_BYTES=$(stat -c %s "$ROOT/$WASM" 2>/dev/null || echo 0)
[ "$WASM_BYTES" -gt 0 ] || { echo "no $WASM in the tarball" >&2; exit 1; }
[ -f "$ROOT/$PAGE" ] || { echo "no $PAGE in the tarball" >&2; exit 1; }
[ -f "$ROOT/build-info.txt" ] || { echo "no build-info.txt — rebuild with scripts/$BUILDER" >&2; exit 1; }
echo "   build $BUILD: $FILES files, wasm $WASM_BYTES B, page $PAGE"

echo "== containers =="
for c in $CONTAINERS; do
  docker ps --format '{{.Names}}' | grep -qx "$c" || { echo "container $c is not running" >&2; exit 1; }
  docker exec -u 0 "$c" test -d "$ASSETS" || { echo "$ASSETS missing in $c"; exit 1; }
  echo "   $c ok"
done

JSON=$UPLOAD/current.json
printf '{"build":"%s","engine":"%s","files":%s,"wasm":%s,"installed":"%s"}\n' \
  "$BUILD" "$ENGINE" "$FILES" "$WASM_BYTES" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$JSON"
cat "$JSON"

echo "== install $BUILD =="
for c in $CONTAINERS; do
  docker exec -u 0 "$c" rm -rf "$SUITE/$BUILD" || exit 1
  docker exec -u 0 "$c" mkdir -p "$SUITE/$BUILD" || exit 1
  docker cp "$ROOT/." "$c:$SUITE/$BUILD/" || exit 1
  docker cp "$JSON" "$c:$SUITE/current.json" || exit 1
  docker exec -u 0 "$c" chmod -R a+rX "$SUITE/$BUILD" || exit 1
  docker exec -u 0 "$c" chmod a+r "$SUITE/current.json" || exit 1
done

TAILN=$((KEEP + 1))
echo "== prune (keep $KEEP builds) =="
for c in $CONTAINERS; do
  docker exec -u 0 "$c" sh -c "
    cd '$SUITE' || exit 0
    for entry in *; do
      [ -e \"\$entry\" ] || continue
      [ \"\$entry\" = current.json ] && continue
      if [ -d \"\$entry\" ] && expr \"\$entry\" : '^[0-9a-f]\{8,64\}\$' >/dev/null 2>&1; then continue; fi
      rm -rf -- \"\$entry\" && echo \"   removed stale \$entry\"
    done
    ls -1dt */ 2>/dev/null | tail -n +$TAILN | while read -r old; do
      rm -rf -- \"\$old\" && echo \"   pruned \$old\"
    done
  "
done

echo "== verify =="
for c in $CONTAINERS; do
  printf '   %s: ' "$c"
  docker exec -u 0 "$c" sh -lc "test -f $SUITE/current.json && test -f $SUITE/$BUILD/$PAGE && test -f $SUITE/$BUILD/$WASM && echo 'current.json + $BUILD engine present' || echo MISSING"
done

echo "== serve =="
sleep 1
# No tenant host is fixed here: the operator names the site being deployed.
BASE="${SITE_URL:?set SITE_URL}/assets/suite/unified/$ENGINE"
printf '   current.json: '
curl -sS --max-time 60 "$BASE/current.json" || echo 'unreachable'
echo
printf '   %s: ' "$PAGE"
curl -sS -o /dev/null -w '%{http_code} %{content_type}\n' --max-time 60 "$BASE/$BUILD/$PAGE"
printf '   wasm: '
curl -sSI --compressed --max-time 90 "$BASE/$BUILD/$WASM" \
  | tr -d '\r' | grep -iE '^(HTTP|content-length|content-encoding|content-type)'
echo done
