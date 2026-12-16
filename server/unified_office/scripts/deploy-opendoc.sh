#!/bin/bash
# Installs the OpenDoc engine static site into the running site (both containers).
#
# The engine is served from an immutable, build-addressed directory:
#
#   <assets>/suite/unified/opendoc/<build>/editor.html
#   <assets>/suite/unified/opendoc/<build>/src/*.mjs
#   <assets>/suite/unified/opendoc/current.json    {"build":"<build>", ...}
#
# The build id is part of every URL, and that is not cosmetic. The first deploy
# shipped the engine from a fixed path, and then a `.mjs` MIME fix could not
# reach any browser that already held the response: nginx answered 304 Not
# Modified for unchanged files, and the browser reused the cached headers —
# still `application/octet-stream` — so the module graph stayed rejected with
# "Failed to load module script" forever, in every profile that had visited the
# bad build. Only a URL change evicts that, so a build change now is a URL
# change. The host reads `current.json` with `cache: 'no-store'` and mounts the
# build it names (`frontend/src/apps/writer/pages/OpenDocDocument.vue`).
#
# usage: deploy-opendoc.sh <opendoc.tgz>
# env:   KEEP=2          how many previous builds to keep on disk
#        OPENDO_BUILD=x force a build id instead of the tarball hash
set -u
export PATH="/usr/bin:/bin"

BENCH=/home/frappe/frappe-bench
ASSETS=$BENCH/sites/assets
SUITE=$ASSETS/suite/unified/opendoc
TARBALL="${1:-}"
KEEP="${KEEP:-2}"

[ -n "$TARBALL" ] && [ -f "$TARBALL" ] || { echo "usage: $0 <opendoc.tgz>"; exit 2; }

BUILD="${OPENDO_BUILD:-$(sha256sum "$TARBALL" | cut -c1-12)}"
echo "== unpack =="
rm -rf /root/opendoc-upload && mkdir -p /root/opendoc-upload
tar xzf "$TARBALL" -C /root/opendoc-upload
ROOT=$(find /root/opendoc-upload -mindepth 1 -maxdepth 1 -type d | head -1)
[ -n "$ROOT" ] || { echo "tarball has no top-level directory"; exit 1; }

FILES=$(find "$ROOT" -type f | wc -l)
WASM=$(stat -c %s "$ROOT/pkg/casual_doc_wasm_bg.wasm" 2>/dev/null || echo 0)
[ "$WASM" -gt 0 ] || { echo "no pkg/casual_doc_wasm_bg.wasm in the tarball"; exit 1; }
# A share link is opened by a bare tab with no host page behind it. The provider
# and the identity handshake live in the engine tree (`build-opendoc.sh` adds
# them); a tree without them opens share links that can never join a room, so a
# tarball predating them is refused rather than deployed silently.
[ -f "$ROOT/share-provider.js" ] || { echo "tarball has no share-provider.js — rebuild with scripts/build-opendoc.sh"; exit 1; }
grep -q 'share-provider.js' "$ROOT/editor.html" || { echo "editor.html does not load share-provider.js"; exit 1; }
echo "   build $BUILD: $FILES files, wasm $WASM B"

echo "== containers =="
C_BACKEND=$(docker ps --format '{{.Names}}' | grep -m1 -E 'backend' || true)
C_FRONTEND=$(docker ps --format '{{.Names}}' | grep -m1 -E 'frontend' || true)
echo "backend:  ${C_BACKEND:-none}"
echo "frontend: ${C_FRONTEND:-none}"
[ -n "${C_BACKEND:-}" ] || { echo "no backend container found"; exit 1; }

TARGETS="${C_BACKEND} ${C_FRONTEND}"
for c in $TARGETS; do
  docker exec -u 0 "$c" test -d "$ASSETS" || { echo "$ASSETS missing in $c"; exit 1; }
done

JSON=/root/opendoc-upload/current.json
printf '{"build":"%s","files":%s,"wasm":%s,"installed":"%s"}\n' \
  "$BUILD" "$FILES" "$WASM" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$JSON"
cat "$JSON"

echo "== install $BUILD =="
for c in $TARGETS; do
  docker exec -u 0 "$c" rm -rf "$SUITE/$BUILD" || exit 1
  docker exec -u 0 "$c" mkdir -p "$SUITE/$BUILD" || exit 1
  docker cp "$ROOT/." "$c:$SUITE/$BUILD/" || exit 1
  docker cp "$JSON" "$c:$SUITE/current.json" || exit 1
  docker exec -u 0 "$c" chmod -R a+rX "$SUITE/$BUILD" || exit 1
  docker exec -u 0 "$c" chmod a+r "$SUITE/current.json" || exit 1
done

# Drop everything at the engine root that is not a live build or the manifest.
# The first deploy put the engine files here directly; leaving that copy behind
# would keep serving the pre-MIME-fix URLs to anybody who still has them cached.
TAILN=$((KEEP + 1))
echo "== prune (keep $KEEP builds) =="
for c in $TARGETS; do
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
for c in $TARGETS; do
  printf '   %s: ' "$c"
  docker exec -u 0 "$c" sh -lc "test -f $SUITE/current.json && test -f $SUITE/$BUILD/editor.html && test -f $SUITE/$BUILD/pkg/casual_doc_wasm_bg.wasm && echo 'current.json + $BUILD engine present' || echo 'MISSING'"
done

echo "== serve =="
sleep 1
# No tenant host is fixed here: the operator names the site being deployed.
BASE="${SITE_URL:?set SITE_URL}/assets/suite/unified/opendoc"
printf '   current.json: '
curl -sS --max-time 60 "$BASE/current.json" || echo 'unreachable'
printf '   editor.html:  '
curl -sS -o /dev/null -w '%{http_code} %{content_type}\n' --max-time 60 "$BASE/$BUILD/editor.html"
printf '   main.js:      '
curl -sS -o /dev/null -w '%{http_code} %{content_type}\n' --max-time 60 "$BASE/$BUILD/src/main.js"
echo done
