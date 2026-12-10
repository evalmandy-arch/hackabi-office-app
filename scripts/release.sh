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
  -e HOME=/tmp/ho-home -e YARN_CACHE_FOLDER=/tmp/ho-yarn-cache \
  -e NODE_OPTIONS=--max-old-space-size=6144 \
  "$NODE_IMAGE" bash -c \
    'mkdir -p /tmp/ho-home /tmp/ho-yarn-cache && node -v && yarn install --frozen-lockfile && yarn build' \
    2>&1 | tee "$WORK/build.log"

cp -a "$WORK/server/suite/public/frontend/." "$ASSETS/"
cp -a "$WORK/server/suite/www/suite.html" "$OUT/suite.html"
cp -a "$WORK/server/suite/www/service-worker.js" "$OUT/service-worker.js"

ALLOWLIST="$(grep -vE '^#|^$' "$ROOT/scripts/reproducible-allowlist.txt" | paste -sd, -)"
"$PY" "$ROOT/scripts/release_utils.py" hash-tree "$ASSETS" \
  --out "$OUT/asset-hashes.json" --allowlist "$ALLOWLIST"

if [[ -n "${IMAGE_DIGESTS:-}" && -f "$IMAGE_DIGESTS" ]]; then
  cp "$IMAGE_DIGESTS" "$OUT/image-digests.json"
else
  echo '{}' > "$OUT/image-digests.json"
  echo "note: no IMAGE_DIGESTS supplied; image digests left empty (CI fills them)"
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
