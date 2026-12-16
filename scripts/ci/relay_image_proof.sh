#!/usr/bin/env bash
# Builds the shipped collaboration relay image from share/Dockerfile and proves
# the grant verifier inside it is byte-identical to the tested one.
#
# The pinned opendoc-relay binary is not in the repository (the owner supplies
# it), so a clearly labelled stub satisfies the COPY. This proves image layout
# and shipped code, not relay behaviour.
set -uo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
DOCKER=${DOCKER:-docker}
SRC=$ROOT/server/unified_office/share
IMAGE=ho-opendoc-share:verify
CTX=$(mktemp -d "${TMPDIR:-/tmp}/relay-image.XXXXXX")
trap 'rm -rf "$CTX"' EXIT

cp "$SRC/Dockerfile" "$SRC/app.mjs" "$SRC/atomic.mjs" "$CTX/" || exit 1
cp -r "$SRC/lib" "$CTX/lib" || exit 1
printf '#!/bin/sh\necho "stub opendoc-relay: the pinned binary is supplied by the owner"\n' > "$CTX/opendoc-relay"
chmod +x "$CTX/opendoc-relay"

# Under WSL the Docker CLI is the Windows executable: it needs a Windows path.
build_ctx=$CTX
if command -v wslpath >/dev/null 2>&1 && [ "${DOCKER##*/}" = docker.exe ]; then
  build_ctx=$(wslpath -w "$CTX" | tr '\\' '/')
fi

if ! "$DOCKER" info >/dev/null 2>&1; then
  if [ "${ALLOW_DOCKER_SKIP:-0}" = 1 ]; then
    echo "SKIP: Docker is not reachable from this shell (CI runs this check)"
    exit 0
  fi
  echo "FAIL: Docker is not reachable"
  exit 1
fi

echo "== build $IMAGE from share/Dockerfile =="
"$DOCKER" build -t "$IMAGE" "$build_ctx" || exit 1

echo "== files in the shipped image =="
"$DOCKER" run --rm --entrypoint ls "$IMAGE" -la /opt/opendoc-share /opt/opendoc-share/lib || exit 1

echo "== the shipped grant verifier must equal the tested one =="
expected=$(sha256sum "$SRC/lib/grant.mjs" | cut -d' ' -f1)
actual=$("$DOCKER" run --rm --entrypoint sha256sum "$IMAGE" /opt/opendoc-share/lib/grant.mjs | cut -d' ' -f1)
echo "tested: $expected"
echo "shipped: $actual"
if [ -z "$actual" ] || [ "$expected" != "$actual" ]; then
  echo "the shipped grant verifier is missing or differs from the tested code"
  exit 1
fi
echo "shipped relay code matches the tested commit"
