#!/usr/bin/env bash
# Build the two pinned service-backed suite apps from exact upstream commits.
#
# Both apps are self-hosted upstream projects, not Frappe apps. This script is
# the install step: it fetches the pinned SHA, applies the ONE host patch each
# needs to live under a path on office.hackabi.com, and builds a local image.
# Secrets are never copied into the image; compose supplies them at runtime.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WORK="${WORK_DIR:-/tmp/office-apps-build}"

DUET_REPO="https://github.com/CopilotKit/OpenDuet.git"
DUET_PIN="55f1ef113584e748bc2abb7c0d8d97753e9748db"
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
RUN mkdir -p /data/storage
EXPOSE 3000
CMD ["sh", "-c", "npm run db:migrate && npm start"]
DOCKER
docker build -f "$WORK/signudoc/Dockerfile.hackabi" -t hackabi-signudoc:latest "$WORK/signudoc"

echo "== OpenDuet @ $DUET_PIN =="
fetch_pin "$DUET_REPO" "$DUET_PIN" "$WORK/openduet"
python3 - "$WORK/openduet/openbot/app/vite.config.ts" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1])
s = p.read_text(encoding="utf-8")
anchor = "export default defineConfig({\n"
assert s.count(anchor) == 1, "OpenDuet vite.config.ts changed upstream"
s = s.replace(anchor, anchor + '  // Host patch: serve under /duet on office.hackabi.com.\n  base: process.env.APP_BASE_PATH || "/",\n', 1)
p.write_text(s, encoding="utf-8")
PY
cat > "$WORK/openduet/Dockerfile.hackabi" <<'DOCKER'
FROM oven/bun:1.4.3-slim AS build
WORKDIR /src/openbot
COPY . .
RUN bun install --frozen-lockfile
RUN bun run build
FROM oven/bun:1.4.3-slim
WORKDIR /src/openbot
ENV NODE_ENV=production
COPY --from=build /src/openbot .
EXPOSE 3001 3010
# The app (3010) proxies /api to the server (3001); Traefik targets 3010.
CMD ["sh", "-c", "bun server/index.ts & bun app/serve.ts"]
DOCKER
docker build -f "$WORK/openduet/Dockerfile.hackabi" -t hackabi-duet:latest "$WORK/openduet"

echo "== images =="
docker images --format '{{.Repository}}:{{.Tag}} {{.Size}}' | grep -E 'hackabi-(duet|signudoc)'
echo "APP IMAGES OK"
