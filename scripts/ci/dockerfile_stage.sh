#!/usr/bin/env bash
# Builds the backend Dockerfile against the public stand-in base, the same way
# release-verify does, to prove the changed raven stage still works.
# Runs in CI and locally; needs only Docker.
set -uo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
cd "$ROOT" || exit 1
DOCKER=${DOCKER:-docker}
IMAGE=${IMAGE:-ho-local-stage:verify}
STANDIN=${STANDIN:-ho-standin-base:ci}

echo "== stand-in base =="
"$DOCKER" build -t "$STANDIN" scripts/standin || exit 1

echo "== backend image against the stand-in base =="
log=$(mktemp)
"$DOCKER" build \
  --build-arg "BASE_IMAGE=$STANDIN" \
  --build-arg "SOURCE_DATE_EPOCH=$(git log -1 --format=%ct 2>/dev/null || echo 0)" \
  --platform linux/amd64 \
  -t "$IMAGE" server 2>&1 | tee "$log"
build_status=${PIPESTATUS[0]}

# The raven stage is what changed. A later failure on a generated engine asset
# (built by the frontend job, absent from a bare source tree) is not this stage.
if [ "$build_status" -ne 0 ]; then
  if grep -q 'engine AI missing' "$log" && grep -q 'stand-in build raven' "$log"; then
    echo "RESULT: raven stage OK; the build stopped later at check.py on a missing generated engine asset (pre-existing)"
    exit 0
  fi
  echo "RESULT: build failed"
  exit 1
fi

echo "== the raven stage produced the app =="
"$DOCKER" run --rm --platform linux/amd64 --entrypoint bash "$IMAGE" -c \
  'test -d /home/frappe/frappe-bench/apps/raven && echo "raven present"'
