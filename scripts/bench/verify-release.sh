#!/bin/bash
# Post-deploy smoke check. Run from anywhere with SSH access to the app host:
#   ssh <host> 'bash /tmp/verify-release.sh'
# Exits non-zero on any broken route, shell asset or missing cache generation.
set -u
HOST=${1:-https://desk.hackabi.com}
fail=0

check() {
  local url=$1 expected=${2:-200}
  local code
  code=$(curl -s -o /dev/null -w '%{http_code}' "$url")
  if [ "$code" != "$expected" ]; then
    echo "FAIL $code (expected $expected) $url"
    fail=1
  fi
}

echo "== routes =="
for path in /suite /writer /slides /sheets /pdf /ai/ /ai/sign-in /api/status; do
  check "$HOST$path"
done

echo "== shell assets =="
html=$(curl -s "$HOST/suite")
base="$HOST/assets/suite/frontend"
for path in $(echo "$html" | grep -oE 'href="/assets/suite/frontend/[^"]+"|src="/assets/suite/frontend/[^"]+"' \
  | sed -E 's#.*/assets/suite/frontend/##; s/"$//' | sort -u); do
  check "$base/$path"
done

entry=$(echo "$html" | grep -oE 'assets/index-[A-Za-z0-9_-]+\.js' | head -1)
echo "entry: $entry"
[ -n "$entry" ] || { echo "FAIL no entry chunk"; fail=1; }

echo "== service worker =="
sw=$(echo "$html" | grep -oE 'service-worker\.js\?v=[0-9]+' | head -1)
echo "registration: $sw"
[ -n "$sw" ] || { echo "FAIL no versioned registration"; fail=1; }
# Pass EXPECT_CACHE when running on a host without the source checkout, e.g.
#   EXPECT_CACHE=slides-assets-v7 bash /tmp/verify-release.sh
cache=${EXPECT_CACHE:-}
if [ -z "$cache" ]; then
  source_file="$(dirname "$0")/../../server/frontend/src/apps/slides/utils/slidesCaches.js"
  if [ -f "$source_file" ]; then
    cache=$(grep -oE "ASSETS_CACHE_NAME = '[^']+'" "$source_file" | sed -E "s/.*'([^']+)'.*/\1/" || true)
  fi
fi
if [ -n "$cache" ]; then
  body=$(curl -s "$HOST/$sw")
  echo "$body" | grep -q "$cache" || { echo "FAIL worker missing $cache"; fail=1; }
fi

echo "== stale bundles =="
for stale in SheetEditor-BkjXVAJr.js; do
  code=$(curl -s -o /dev/null -w '%{http_code}' "$base/assets/$stale")
  [ "$code" = 404 ] || { echo "FAIL stale asset still served: $stale ($code)"; fail=1; }
done

if [ "$fail" -ne 0 ]; then
  echo "RELEASE CHECK FAILED"
  exit 1
fi
echo "RELEASE CHECK OK"
