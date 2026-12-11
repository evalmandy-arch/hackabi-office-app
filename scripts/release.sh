#!/usr/bin/env bash
# T0.1 release builder: static asset bundle + release-manifest.json.
# Idempotent and cache-aware. CACHE_DIR persists the Yarn cache, the frontend
# workspace and the BuildKit cache between runs in the same runner, which is
# exactly what makes a warm build measurable. Nothing here touches a live host.
set -euo pipefail

VERSION="${1:?usage: scripts/release.sh <version>}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PYTHON:-python3}"
NODE_IMAGE="${NODE_IMAGE:-node:24-bookworm-slim}"
# The private base image is arm64-only; its digest has no amd64 manifest.
IMAGE_PLATFORM="${IMAGE_PLATFORM:-linux/arm64}"
CACHE_DIR="${CACHE_DIR:-/tmp/ho-release-cache}"
OUT="$ROOT/dist/release-$VERSION"
WORK="$CACHE_DIR/work"
ASSETS="$OUT/frontend"
MANIFEST="$ROOT/release-manifest.json"
# The build epoch is the commit timestamp, not 0: every rebuild of the same
# commit gets identical bytes, while different commits do not share a clock.
SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(git -C "$ROOT" log -1 --format=%ct)}"
export SOURCE_DATE_EPOCH
export RELEASE_VERSION="$VERSION"
GIT_COMMIT="$(git -C "$ROOT" rev-parse HEAD)"

mkdir -p "$CACHE_DIR" "$WORK" "$ASSETS" "$CACHE_DIR/yarn-cache" "$CACHE_DIR/home"

echo "== sync sources into persistent workspace: $WORK =="
# The workspace (and its node_modules) is reused on the next run. Only repo
# sources are overwritten; build output is cleared below.
tar -C "$ROOT" \
  --exclude='server/node_modules' \
  --exclude='server/unified_office/frontend/node_modules' \
  --exclude='server/suite/public/frontend' \
  --exclude='server/suite/www/suite.html' \
  --exclude='server/suite/www/service-worker.js' \
  --exclude='dist' \
  --exclude='.git' \
  -cf - server | tar -C "$WORK" -xf -
rm -rf "$WORK/server/suite/public/frontend" \
       "$WORK/server/suite/www/suite.html" \
       "$WORK/server/suite/www/service-worker.js"

echo "== build static assets: $VERSION =="
docker run --rm \
  --user "$(id -u):$(id -g)" \
  -v "$CACHE_DIR:/cache" -w /cache/work/server \
  -e HOME=/cache/home -e YARN_CACHE_FOLDER=/cache/yarn-cache \
  -e NODE_OPTIONS=--max-old-space-size=6144 \
  "$NODE_IMAGE" bash -c \
    'node -v && yarn install --frozen-lockfile && yarn build' \
    2>&1 | tee "$OUT/build.log"

cp -a "$WORK/server/suite/public/frontend/." "$ASSETS/"
cp -a "$WORK/server/suite/www/suite.html" "$OUT/suite.html"
cp -a "$WORK/server/suite/www/service-worker.js" "$OUT/service-worker.js"

ALLOWLIST="$(grep -vE '^#|^$' "$ROOT/scripts/reproducible-allowlist.txt" | paste -sd, -)"
"$PY" "$ROOT/scripts/release_utils.py" hash-tree "$ASSETS" \
  --out "$OUT/asset-hashes.json" --allowlist "$ALLOWLIST"

if [[ "${BUILD_IMAGE:-0}" == "1" ]]; then
  IMAGE="${IMAGE:-ghcr.io/evalmandy-arch/hackabi-office-backend:v$VERSION}"
  BASE="${BASE_IMAGE:-ghcr.io/evalmandy-arch/hackabi-suite-base:v3}"
  BASE_DIGEST="${BASE_IMAGE_DIGEST:?set BASE_IMAGE_DIGEST to a sha256 digest}"
  CACHE_FROM=()
  if [[ -d "$CACHE_DIR/buildkit" ]]; then
    CACHE_FROM=(--cache-from "type=local,src=$CACHE_DIR/buildkit")
  fi
  echo "== build application image: $IMAGE FROM $BASE@$BASE_DIGEST =="
  DOCKER_BUILDKIT=1 docker build \
    --platform "$IMAGE_PLATFORM" \
    "${CACHE_FROM[@]}" \
    --cache-to "type=local,dest=$CACHE_DIR/buildkit-next,mode=max" \
    --build-arg BUILDKIT_INLINE_CACHE=1 \
    --build-arg "BASE_IMAGE=$BASE@$BASE_DIGEST" \
    --build-arg "SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-0}" \
    --tag "$IMAGE" "$ROOT/server"
  rm -rf "$CACHE_DIR/buildkit"
  mv "$CACHE_DIR/buildkit-next" "$CACHE_DIR/buildkit"
  DIGEST="$(docker image inspect "$IMAGE" --format '{{.Id}}')"
  "$PY" - "$IMAGE" "$DIGEST" "$BASE@$BASE_DIGEST" "$OUT/image-digests.json" <<'PY'
import json, sys
with open(sys.argv[4], "w", encoding="utf-8") as handle:
    json.dump({"image": {sys.argv[1]: sys.argv[2]}, "base_image": sys.argv[3]}, handle, indent=2, sort_keys=True)
PY
elif [[ -n "${IMAGE_DIGESTS:-}" && -f "$IMAGE_DIGESTS" ]]; then
  cp "$IMAGE_DIGESTS" "$OUT/image-digests.json"
else
  echo '{}' > "$OUT/image-digests.json"
  echo "note: BUILD_IMAGE=0 and no IMAGE_DIGESTS; image digests left empty (CI fills them)"
fi

# Build metadata used to live in a timestamped build-info.txt staged beside
# the assets. It now travels in the manifest, so it never invalidates an image
# layer and the image itself carries no per-run metadata file.
"$PY" - "$OUT/build-metadata.json" "$GIT_COMMIT" "$SOURCE_DATE_EPOCH" <<'PY'
import json, os, sys
path, sha, epoch = sys.argv[1:4]
with open(path, "w", encoding="utf-8") as handle:
    json.dump({
        "git_commit": sha,
        "git_commit_timestamp": epoch,
        "source_date_epoch": epoch,
        "github_run_id": os.environ.get("GITHUB_RUN_ID", ""),
        "github_run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT", ""),
        "github_ref": os.environ.get("GITHUB_REF", ""),
        "github_sha": os.environ.get("GITHUB_SHA", sha),
        "node": os.environ.get("NODE_IMAGE", "node:24-bookworm-slim"),
        "version": os.environ.get("RELEASE_VERSION", ""),
    }, handle, indent=2, sort_keys=True)
PY

"$PY" "$ROOT/scripts/release_utils.py" manifest \
  --version "$VERSION" \
  --repo-sha "$GIT_COMMIT" \
  --apps-json "$ROOT/apps.json" \
  --asset-hashes "$OUT/asset-hashes.json" \
  --image-digests "$OUT/image-digests.json" \
  --out "$MANIFEST" \
  --repo-root "$ROOT" \
  --metadata-json "$OUT/build-metadata.json"

echo "release $VERSION complete: $OUT ($(wc -l < "$OUT/asset-hashes.json") asset lines)"
