#!/usr/bin/env bash
# Build the pinned service-backed suite app from its exact upstream commit.
#
# SignuDoc is a self-hosted upstream project, not a Frappe app. This script is
# the install step: it fetches the pinned SHA, applies the host patches it
# needs (the /sign base path and the self-hosted SMTP email driver), and builds
# a local image. Secrets are never copied into the image; compose supplies them
# at runtime.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK="${WORK_DIR:-/tmp/office-apps-build}"

SIGN_REPO="https://github.com/NYLLON-SOFTWARE/SignuDoc.git"
SIGN_PIN="4d16b882ae87a227fccb062a03244a4399473606"

fetch_pin() {
	local repo="$1" pin="$2" dest="$3"
	rm -rf "$dest"
	git init --quiet "$dest"
	git -C "$dest" remote add origin "$repo"
	git -C "$dest" fetch --quiet --depth 1 origin "$pin"
	git -C "$dest" checkout --quiet FETCH_HEAD
	[ "$(git -C "$dest" rev-parse HEAD)" = "$pin" ] || {
		echo "pin mismatch for $repo" >&2
		exit 1
	}
}

echo "== SignuDoc @ $SIGN_PIN =="
fetch_pin "$SIGN_REPO" "$SIGN_PIN" "$WORK/signudoc"

# Host patch 1: serve under /sign on office.hackabi.com.
python3 - "$WORK/signudoc/next.config.ts" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1])
s = p.read_text(encoding="utf-8")
anchor = "const nextConfig: NextConfig = {\n"
assert s.count(anchor) == 1, "SignuDoc next.config.ts changed upstream"
s = s.replace(anchor, anchor + '  // Host patch: serve under /sign on office.hackabi.com.\n  basePath: process.env.APP_BASE_PATH || "",\n', 1)
p.write_text(s, encoding="utf-8")
PY

# Host patch 2: EMAIL_DRIVER=smtp through the Suite relay. The same patch works
# when run from this repo or when copied next to the script on the server.
PATCH="${SIGNUDOC_PATCH:-}"
if [ -z "$PATCH" ]; then
	for candidate in \
		"$SCRIPT_DIR/0001-smtp-email-driver.patch" \
		"$SCRIPT_DIR/../../server/unified_office/patches/signudoc/0001-smtp-email-driver.patch"
	do
		if [ -f "$candidate" ]; then
			PATCH="$candidate"
			break
		fi
	done
fi
if [ -z "$PATCH" ] || [ ! -f "$PATCH" ]; then
	echo "SMTP patch not found. Set SIGNUDOC_PATCH to 0001-smtp-email-driver.patch." >&2
	exit 1
fi
echo "== applying $PATCH =="
git -C "$WORK/signudoc" apply --check "$PATCH"
git -C "$WORK/signudoc" apply "$PATCH"

cat > "$WORK/signudoc/Dockerfile.hackabi" <<'DOCKER'
FROM node:24-bookworm-slim AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build
FROM node:24-bookworm-slim
WORKDIR /app
ENV NODE_ENV=production
COPY package*.json ./
RUN npm ci --omit=dev
COPY --from=build /app/.next ./.next
COPY --from=build /app/public ./public
COPY --from=build /app/next.config.ts ./next.config.ts
# next.config.ts imports a type module at runtime, and `db:migrate` needs the
# migration runner and SQL files. Copy the source the build stage already has
# so `npm start` and the container CMD both find their files.
COPY --from=build /app/src ./src
COPY --from=build /app/db ./db
RUN mkdir -p /data/storage
EXPOSE 3000
CMD ["sh", "-c", "npm run db:migrate && npm start"]
DOCKER
docker build -f "$WORK/signudoc/Dockerfile.hackabi" -t hackabi-signudoc:latest "$WORK/signudoc"

echo "== images =="
docker images --format '{{.Repository}}:{{.Tag}} {{.Size}}' | grep 'hackabi-signudoc'
echo "APP IMAGE OK"
