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
echo "== @tiptap/y-tiptap link diagnostic =="
ls -la "$WORK/server/node_modules/@tiptap/" 2>&1 | head -12 || true
readlink -f "$WORK/server/node_modules/@tiptap/y-tiptap" 2>&1 || true
ls -la "$WORK/server/frontend/packages/collab-prosemirror/dist/" 2>&1 | head -8 || true
LOCK_HASH="$(sha256sum "$ROOT/server/pnpm-lock.yaml" | cut -d' ' -f1)"
if [[ -f "$CACHE_DIR/work/pnpm-lock.sha" \
      && -d "$WORK/server/node_modules" \
      && "$(cat "$CACHE_DIR/work/pnpm-lock.sha")" == "$LOCK_HASH" ]]; then
  echo "pnpm install skipped: lockfile unchanged and node_modules present"
else
  docker run --rm \
    --user "$(id -u):$(id -g)" \
    -v "$CACHE_DIR:/cache" -w /cache/work/server \
    -e HOME=/cache/home -e PNPM_HOME=/cache/pnpm -e PNPM_STORE_DIR=/cache/pnpm-store \
    -e PATH="/cache/pnpm/bin:/usr/local/bin:/usr/bin:/bin" \
    -e NODE_OPTIONS=--max-old-space-size=6144 \
    "$NODE_IMAGE" bash -c \
      'node -v && npm i -g --prefix /cache/pnpm pnpm@12.10.1 >/dev/null && pnpm install --frozen-lockfile' \
      2>&1 | tee "$OUT/install.log"
  printf '%s\n' "$LOCK_HASH" > "$CACHE_DIR/work/pnpm-lock.sha"
fi
docker run --rm \
  --user "$(id -u):$(id -g)" \
  -v "$CACHE_DIR:/cache" -w /cache/work/server \
  -e HOME=/cache/home -e PNPM_HOME=/cache/pnpm -e PNPM_STORE_DIR=/cache/pnpm-store \
  -e PATH="/cache/pnpm/bin:/usr/local/bin:/usr/bin:/bin" \
  -e NODE_OPTIONS=--max-old-space-size=6144 \
  -e SOURCE_DATE_EPOCH="$SOURCE_DATE_EPOCH" \
  "$NODE_IMAGE" bash -c 'node -v && pnpm build' \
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
  # A value that is not a sha256 digest is a clearly labelled stand-in tag
  # used only by CI verification (QEMU cannot run the real base's Node build).
  if [[ "$BASE_DIGEST" == sha256:* ]]; then
    BASE_REF="$BASE@$BASE_DIGEST"
  else
    BASE_REF="$BASE"
    echo "note: $BASE_REF is a TEST stand-in, not the private production base"
  fi
  if [[ "${COPY_ASSETS_TO_CONTEXT:-0}" == "1" || "${STANDIN:-0}" == "1" ]]; then
    # The SPA is built in $CACHE_DIR, but the Docker context is $ROOT/server.
    # Put the real built assets into the context so check.py still proves the
    # image carries the same bytes as the release manifest. Clear the
    # destination first: stale chunks from an earlier run would make the
    # context (and therefore every image layer after COPY) differ between the
    # cold and warm builds.
    mkdir -p "$ROOT/server/suite/public/frontend" "$ROOT/server/suite/www"
    rm -rf "$ROOT/server/suite/public/frontend"
    mkdir -p "$ROOT/server/suite/public/frontend"
    cp -a "$ASSETS/." "$ROOT/server/suite/public/frontend/"
    cp -a "$OUT/suite.html" "$ROOT/server/suite/www/suite.html"
    cp -a "$OUT/service-worker.js" "$ROOT/server/suite/www/service-worker.js"
  fi
  if [[ "${STANDIN:-0}" == "1" ]]; then
    # TEST-ONLY engine placeholders: check.py asserts these files exist and
    # contain the host hooks. They are not shipped anywhere except this test
    # image and are never copied into the real release artifact.
    U="$ROOT/server/suite/public/unified"
    for engine in xlsx pptx; do
      mkdir -p "$U/$engine/ai"
      for f in ai_init.mjs ai_panel.mjs ai_adapter.mjs ai_dock.css; do : > "$U/$engine/ai/$f"; done
      printf 'ai/ai_init.mjs editor-host.js __opencalcHostSave ++tries > 4000\n' > "$U/$engine/editor.html"
      printf 'window.__opencalcHostSave = 1;\n' > "$U/$engine/editor-host.js"
    done
    mkdir -p "$U/opendoc/src" "$U/opendoc/pkg"
    printf 'share-provider.js id="save" Hackabi\n' > "$U/opendoc/editor.html"
    : > "$U/opendoc/src/main.js"
    : > "$U/opendoc/share-provider.js"
    : > "$U/opendoc/pkg/casual_doc_wasm_bg.wasm"
    : > "$U/opendoc/pkg/casual_doc_wasm.js"
    printf 'test placeholder\n' > "$U/opendoc/build-info.txt"
    mkdir -p "$ROOT/server/unified_office/unified_office/public/frontend/assets"
    : > "$ROOT/server/unified_office/unified_office/public/frontend/assets/index.js"
  fi
  CACHE_FROM=()
  if [[ -d "$CACHE_DIR/buildkit" ]]; then
    CACHE_FROM=(--cache-from "type=local,src=$CACHE_DIR/buildkit")
  fi
  # The cold build embeds its cache (BUILDKIT_INLINE_CACHE=1), so the safest
  # warm source is that exact image tag rather than a re-imported local cache.
  if [[ -n "${CACHE_IMAGE:-}" ]]; then
    CACHE_FROM+=(--cache-from "$CACHE_IMAGE")
  fi
  CACHE_TO=()
  if [[ "${EXPORT_BUILD_CACHE:-1}" == "1" ]]; then
    CACHE_TO=(--cache-to "type=local,dest=$CACHE_DIR/buildkit-next,mode=max")
  fi
  echo "== build application image: $IMAGE FROM $BASE_REF =="
  DOCKER_BUILDKIT=1 docker build \
    --platform "$IMAGE_PLATFORM" \
    "${CACHE_FROM[@]}" "${CACHE_TO[@]}" \
    --build-arg BUILDKIT_INLINE_CACHE=1 \
    --build-arg "BASE_IMAGE=$BASE_REF" \
    --build-arg "SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-0}" \
    --tag "$IMAGE" "$ROOT/server"
  if [[ "${EXPORT_BUILD_CACHE:-1}" == "1" && -d "$CACHE_DIR/buildkit-next" ]]; then
    rm -rf "$CACHE_DIR/buildkit"
    mv "$CACHE_DIR/buildkit-next" "$CACHE_DIR/buildkit"
  fi
  DIGEST="$(docker image inspect "$IMAGE" --format '{{.Id}}')"
  "$PY" - "$IMAGE" "$DIGEST" "$BASE_REF" "$OUT/image-digests.json" <<'PY'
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
