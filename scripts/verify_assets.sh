#!/usr/bin/env bash
# Verify every hashed asset URL referenced by the served SPA shell returns 200.
# Usage: scripts/verify_assets.sh [https://desk.hackabi.com]
set -euo pipefail
BASE=${1:-https://desk.hackabi.com}
BASE=${BASE%/}
TMP=$(mktemp)
trap 'rm -f "$TMP"' EXIT

fail=0
HOST_ARGS=()
if [ -n "${HO_HOST_HEADER:-}" ]; then HOST_ARGS=(-H "Host: $HO_HOST_HEADER"); fi
check() {
  local url=$1 code
  code=$(curl -sS "${HOST_ARGS[@]}" -o /dev/null -w '%{http_code}' --max-time 20 "$url" || true)
  if [ "$code" = "200" ]; then
    echo "PASS $code $url"
  else
    echo "FAIL $code $url"
    fail=$((fail + 1))
  fi
}

check "$BASE/api/method/ping"
check "$BASE/login"

# Collect shells and extract every hashed asset reference.
for shell in "$BASE/suite" "$BASE/assets/suite/suite.html"; do
  code=$(curl -sS "${HOST_ARGS[@]}" -o "$TMP" -w '%{http_code}' --max-time 20 "$shell" || true)
  if [ "$code" != "200" ]; then
    echo "FAIL $code $shell (shell)"
    fail=$((fail + 1))
    continue
  fi
  echo "PASS $code $shell (shell)"
  while IFS= read -r asset; do
      check "$BASE$asset"
  done < <(grep -oE '/assets/suite/[A-Za-z0-9_./-]*[A-Za-z0-9_-]-[A-Za-z0-9_-]{6,}\.(js|css|wasm|svg|png|woff2)' "$TMP" \
    | sed 's#&.*##' | sort -u)
done

# Unified editor entry pages and their direct hashed references.
for engine in opendoc xlsx pptx; do
  editor="$BASE/assets/suite/unified/$engine/editor.html"
  code=$(curl -sS "${HOST_ARGS[@]}" -o "$TMP" -w '%{http_code}' --max-time 20 "$editor" || true)
  if [ "$code" != "200" ]; then
    echo "FAIL $code $editor (editor)"
    fail=$((fail + 1))
    continue
  fi
  echo "PASS $code $editor (editor)"
  while IFS= read -r asset; do
    case "$asset" in
      http*) url="$asset";;
      /*) url="$BASE$asset";;
      *) url="$BASE/assets/suite/unified/$engine/$asset";;
    esac
    check "$url"
  done < <(grep -oE '(src|href)="([^"]+\.(js|css|wasm))"' "$TMP" | sed -E 's/.*="([^"]+)"/\1/' | sort -u)
done

echo "asset check failures=$fail"
[ "$fail" -eq 0 ]
