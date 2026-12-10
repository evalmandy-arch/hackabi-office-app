#!/usr/bin/env bash
# T0.1 release builder: static asset bundle + release-manifest.json.
# The image is built and tagged by CI (container.yml); this script records its
# digest when one is supplied via IMAGE_DIGESTS (JSON file). No live host,
# site, database or router is touched.
set -euo pipefail

VERSION="${1:?usage: scripts/release.sh <version>}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PYTHON:-python3}"
NODE_IMAGE="${NODE_IMAGE:-node:24-bookworm-slim}"
OUT="$ROOT/dist/release-$VERSION"
WORK="$OUT/work"
ASSETS="$OUT/frontend"
MANIFEST="$ROOT/release-manifest.json"

mkdir -p "$WORK" "$ASSETS"
cp -a "$ROOT/apps.json" "$OUT/apps.json"

echo "== build static assets: $VERSION =="
rm -rf "$WORK/server"
mkdir -p "$WORK/server"
tar -C "$ROOT" \
  --exclude='server/node_modules' \
  --exclude='server/unified_office/frontend/node_modules' \
  --exclude='server/suite/public/frontend' \
  --exclude='server/suite/www/suite.html' \
  --exclude='server/suite/www/service-worker.js' \
  -cf - server | tar -C "$WORK" -xf -

docker run --rm \
  --user "$(id -u):$(id -g)" \
  -v "$WORK:/work" -w /work/server \
  -e HOME=/work/home -e YARN_CACHE_FOLDER=/work/yarn-cache \
  -e NODE_OPTIONS=--max-old-space-size=6144 \
  "$NODE_IMAGE" bash -c \
    'mkdir -p /work/home /work/yarn-cache && node -v && yarn install --frozen-lockfile && yarn build' \
    2>&1 | tee "$WORK/build.log"

cp -a "$WORK/server/suite/public/frontend/." "$ASSETS/"
cp -a "$WORK/server/suite/www/suite.html" "$OUT/suite.html"
cp -a "$WORK/server/suite/www/service-worker.js" "$OUT/service-worker.js"

ALLOWLIST="$(grep -vE '^#|^$' "$ROOT/scripts/reproducible-allowlist.txt" | paste -sd, -)"
"$PY" "$ROOT/scripts/release_utils.py" hash-tree "$ASSETS" \
  --out "$OUT/asset-hashes.json" --allowlist "$ALLOWLIST"

if [[ "${BUILD_IMAGE:-0}" == "1" ]]; then
  IMAGE="${IMAGE:-ghcr.io/evalmandy-arch/hackabi-office-backend:v$VERSION}"
  BASE="${BASE_IMAGE:-ghcr.io/evalmandy-arch/hackabi-suite-base:v3}"
  # A digest is mandatory: a mutable base tag would make the same release
  # source produce different images on different days.
  BASE_DIGEST="${BASE_IMAGE_DIGEST:?set BASE_IMAGE_DIGEST to an immutable @sha256 digest}"
  echo "== build application image: $IMAGE FROM $BASE@$BASE_DIGEST =="
  DOCKER_BUILDKIT=1 docker build \
    --build-arg BUILDKIT_INLINE_CACHE=1 \
    --build-arg "BASE_IMAGE=$BASE@$BASE_DIGEST" \
    --build-arg "SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-0}" \
    --tag "$IMAGE" "$ROOT/server"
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

"$PY" "$ROOT/scripts/release_utils.py" manifest \
  --version "$VERSION" \
  --repo-sha "$(git -C "$ROOT" rev-parse HEAD)" \
  --apps-json "$ROOT/apps.json" \
  --asset-hashes "$OUT/asset-hashes.json" \
  --image-digests "$OUT/image-digests.json" \
  --out "$MANIFEST" \
  --repo-root "$ROOT"

echo "release $VERSION complete: $OUT ($(wc -l < "$OUT/asset-hashes.json") asset lines)"
