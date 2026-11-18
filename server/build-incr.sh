#!/bin/bash
# Incremental SPA build for the Suite frontend.
#
# A production build here is 4 400 modules; running one to learn that nothing
# changed is how the 12 GB host was taken down twice. This script makes the
# repeat cost zero instead:
#
#   * inputs are content-hashed (src, entry html, Vite/Tailwind config, lock
#     file). An unchanged hash means no build at all;
#   * Vite's own dep cache (node_modules/.vite) is kept, not wiped, so a changed
#     build still skips re-bundling dependencies;
#   * the output directory is NOT emptied (vite.config.ts sets
#     `emptyOutDir: false`), so unchanged chunks keep their content-hashed names
#     and a deploy copies only what is new;
#   * one build at a time, so a retry can never stack on top of a running one;
#   * the heap is capped, so a build can slow the host but cannot OOM the site.
#
# Paths come from this script's own location, so the same file works in the
# checkout and on the host: it builds the `server/` tree it sits in.
#
#   build-incr.sh               build if anything changed, detached by default
#   build-incr.sh --force       build regardless of the stamp
#   build-incr.sh --foreground  stay attached (a release/CI build wants this)
#   build-incr.sh --check       say whether a build is needed; build nothing
#
# Environment: LOG (log file), SPA_ROOT (build a different server tree),
# SPA_HEAP_MB (default 2048).
set -euo pipefail
export PATH=/usr/local/bin:/usr/bin:/bin

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${SPA_ROOT:-$HERE}"
FE="$ROOT/frontend"
OUT="$ROOT/suite/public/frontend"
STAMP="$ROOT/.spa-build-stamp"
LOG="${LOG:-/tmp/spa-build.log}"
LOCK="$ROOT/.spa-build.lock"
HEAP="${SPA_HEAP_MB:-2048}"
FORCE=0
FG=0
CHECK=0
for a in "$@"; do
  case "$a" in
    --force) FORCE=1 ;;
    --foreground) FG=1 ;;
    --check) CHECK=1 ;;
  esac
done

[ -f "$FE/vite.config.ts" ] || {
  echo "$FE/vite.config.ts not found; SPA_ROOT points at the wrong tree" >&2
  exit 1
}
NODE="${NODE:-$(command -v node || echo /usr/local/bin/node)}"

if [ "$FG" = 0 ] && [ "$CHECK" = 0 ] && [ -z "${SPA_BUILD_DETACHED:-}" ]; then
  SPA_BUILD_DETACHED=1 nohup setsid "$0" "$@" >>"$LOG" 2>&1 </dev/null &
  echo "build started in background; log $LOG"
  exit 0
fi

cd "$FE"

sha() {
  # Everything that can change the output: sources, the entry page, both Vite
  # configs, Tailwind, and the workspace's dependency lock. Missing optional
  # files (Tailwind, the lock) are skipped, not fatal.
  {
    find src scripts -type f 2>/dev/null
    for f in index.html package.json tailwind.config.js vite.config.ts \
             vite.sw.config.ts "$ROOT/package.json" "$ROOT/yarn.lock"; do
      if [ -f "$f" ]; then printf '%s\n' "$f"; fi
    done
  } | sort -u | while IFS= read -r f; do sha1sum -- "$f"; done \
    | sha1sum | cut -d' ' -f1
}

INPUTS=$(sha)

if [ "$CHECK" = 1 ]; then
  if [ "$FORCE" = 0 ] && [ "$INPUTS" = "$(cat "$STAMP" 2>/dev/null || true)" ] \
     && [ -d "$OUT/assets" ]; then
    echo "up to date ($INPUTS)"
  else
    echo "needs a build (inputs $INPUTS, stamp $(cat "$STAMP" 2>/dev/null || echo none))"
  fi
  exit 0
fi

exec 9>"$LOCK"
if ! flock -n 9; then
  echo "$(date +%H:%M:%S) another build holds $LOCK; nothing started"
  exit 0
fi

if [ "$FORCE" = 0 ] && [ "$INPUTS" = "$(cat "$STAMP" 2>/dev/null || true)" ] \
   && [ -d "$OUT/assets" ]; then
  echo "$(date +%H:%M:%S) inputs unchanged ($INPUTS) — no build needed"
  exit 0
fi

echo "$(date +%H:%M:%S) building ($INPUTS)"
"$NODE" scripts/copy-noise-suppression-assets.mjs
mkdir -p "$OUT"
NODE_OPTIONS="--max-old-space-size=$HEAP" \
  "$NODE" "$ROOT/node_modules/vite/bin/vite.js" build
# The slides service worker is a second, tiny build (`yarn build` runs both).
NODE_OPTIONS="--max-old-space-size=$HEAP" \
  "$NODE" "$ROOT/node_modules/vite/bin/vite.js" build --config vite.sw.config.ts
echo "$INPUTS" >"$STAMP"
echo "$(date +%H:%M:%S) done; $(ls "$OUT/assets" | wc -l) assets, $(du -sh "$OUT" | cut -f1)"
