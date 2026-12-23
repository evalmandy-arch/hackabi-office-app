#!/usr/bin/env bash
# T0.1 reproducibility gate: clean builds twice, compare content hashes.
#
# Front end: builds in $NODE_IMAGE as a NON-ROOT user (T0.1 fix for the
# root-owned build directory found in T0.0). Backend image: builds the image
# twice with BuildKit inline cache and compares a manifest of installed app
# files plus `bench version`. Set SKIP_IMAGE=1 only when the private base image
# is unavailable; the skip is printed and must be recorded in the task report.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PYTHON:-python3}"
NODE_IMAGE="${NODE_IMAGE:-node:24-bookworm-slim}"
BUILD_ROOT="${BUILD_ROOT:-/tmp/ho-repro}"
WORK="$BUILD_ROOT/work"
RESULT="$BUILD_ROOT/result"
ALLOWLIST_FILE="$ROOT/scripts/reproducible-allowlist.txt"
ALLOWLIST="$(grep -vE '^#|^$' "$ALLOWLIST_FILE" | paste -sd, -)"
BASE_IMAGE="${BASE_IMAGE:-ghcr.io/evalmandy-arch/hackabi-suite-base:v3}"

mkdir -p "$WORK" "$RESULT"
"$PY" -c 'import sys; sys.path.insert(0, "'"$ROOT"'/scripts"); import release_utils' >/dev/null

hash_tree() {
  "$PY" "$ROOT/scripts/release_utils.py" hash-tree "$1" --out "$2" --allowlist "$ALLOWLIST"
}

echo "== front end: two clean builds with $NODE_IMAGE (non-root) =="
rm -rf "$WORK/server" "$WORK/build.log"
mkdir -p "$WORK/server"
tar -C "$ROOT" \
  --exclude='server/node_modules' \
  --exclude='server/unified_office/frontend/node_modules' \
  --exclude='server/suite/public/frontend' \
  --exclude='server/suite/www/suite.html' \
  --exclude='server/suite/www/service-worker.js' \
  -cf - server | tar -C "$WORK" -xf -

UID_VALUE="$(id -u)"
GID_VALUE="$(id -g)"
frontend_build() {
  local n="$1"
  rm -rf "$WORK/server/suite/public/frontend" "$WORK/server/suite/www/suite.html" "$WORK/server/suite/www/service-worker.js"
  echo "-- build $n $(date -u +%Y-%m-%dT%H:%M:%SZ) --"
  local start end
  start=$(date +%s)
  docker run --rm \
    --user "$UID_VALUE:$GID_VALUE" \
    -v "$WORK:/work" -w /work/server \
    -e HOME=/work/home -e YARN_CACHE_FOLDER=/work/yarn-cache \
    -e NODE_OPTIONS=--max-old-space-size=6144 \
    "$NODE_IMAGE" bash -c \
      'mkdir -p /work/home /work/yarn-cache && node -v && yarn install --frozen-lockfile && yarn build' \
      > "$WORK/build-$n.log" 2>&1
  end=$(date +%s)
  echo "build $n: exit=0 seconds=$((end - start))"
  grep -E 'v[0-9]+\.|built in|Done in' "$WORK/build-$n.log" | tail -4 || true
  hash_tree "$WORK/server/suite/public/frontend" "$RESULT/frontend-$n.json"
}

frontend_build 1
frontend_build 2

"$PY" - "$RESULT/frontend-1.json" "$RESULT/frontend-2.json" <<'PY'
import json, sys
first = json.load(open(sys.argv[1]))
second = json.load(open(sys.argv[2]))
missing = sorted(set(first) ^ set(second))
changed = [k for k in sorted(set(first) & set(second)) if first[k] != second[k]]
if missing or changed:
    print("FAIL: front-end build differs")
    for key in missing[:20]:
        print("  missing:", key)
    for key in changed[:20]:
        print("  changed:", key)
    raise SystemExit(1)
print(f"PASS: front-end builds identical ({len(first)} files)")
PY

echo "== backend image: two builds, compare installed contents =="
if [[ "${SKIP_IMAGE:-0}" == "1" ]]; then
  echo "SKIP_IMAGE=1 (reason: ${SKIP_IMAGE_REASON:-not provided})"
  if [[ -n "${GITHUB_ACTIONS:-}" ]]; then
    echo "FAIL: the backend image half must never be skipped in CI"
    exit 1
  fi
  echo "SKIP: local-only waiver; CI will run this half with GHCR credentials"
elif ! docker image inspect "$BASE_IMAGE" >/dev/null 2>&1; then
  echo "FAIL: base image $BASE_IMAGE is not available."
  echo "       In CI this is a hard failure: the image half must never be skipped."
  if [[ -n "${GITHUB_ACTIONS:-}" ]]; then exit 1; fi
  echo "       Locally, set SKIP_IMAGE=1 with an explicit reason to continue."
else
  # SOURCE_DATE_EPOCH removes mtime-derived differences from wheel/apt builds.
  # The Dockerfile forwards it into the image environment.
  export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-0}"
  for n in 1 2; do
    echo "-- image build $n $(date -u +%Y-%m-%dT%H:%M:%SZ) --"
    start=$(date +%s)
    DOCKER_BUILDKIT=1 docker build \
      --build-arg BUILDKIT_INLINE_CACHE=1 \
      --build-arg "BASE_IMAGE=$BASE_IMAGE" \
      --build-arg "SOURCE_DATE_EPOCH=$SOURCE_DATE_EPOCH" \
      --tag "ho-repro:$n" "$ROOT/server" > "$WORK/image-build-$n.log" 2>&1
    end=$(date +%s)
    echo "image build $n: exit=0 seconds=$((end - start))"
    # Full file-tree content hashes, not just two app directories: any package,
    # config or generated file difference must fail the gate. Volatile runtime
    # state (/proc, /dev, /tmp, /var/log) is not part of the image filesystem.
    docker run --rm "ho-repro:$n" bash -c \
      'set -e; cd /home/frappe/frappe-bench; bench version; \
       find /home/frappe/frappe-bench /etc/home-office-image-versions.txt -type f -print0 \
         | sort -z | xargs -0 sha256sum' \
      > "$RESULT/image-$n.txt"
  done
  if diff -u "$RESULT/image-1.txt" "$RESULT/image-2.txt"; then
    echo "PASS: backend image file trees identical with SOURCE_DATE_EPOCH=$SOURCE_DATE_EPOCH"
  else
    echo "FAIL: backend image builds differ"
    exit 1
  fi
fi

echo "== done =="
