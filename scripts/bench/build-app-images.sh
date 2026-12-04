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

# Host patch 3: Frappe signs OIDC tokens with HS256 and publishes no JWKS, so
# Better Auth must not require a verified ID token. The access token is still
# exchanged with Frappe over HTTPS and the userinfo claims decide the account.
python3 - "$WORK/signudoc/src/lib/auth/server.ts" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1])
s = p.read_text(encoding="utf-8")
old = "requireIdTokenVerification: true,"
assert s.count(old) == 1, "SignuDoc auth provider config changed upstream"
p.write_text(s.replace(old, "requireIdTokenVerification: false,"), encoding="utf-8")
PY

# Host patch 4: the app's own client hardcodes /api/auth and builds callback
# URLs from window.location.origin. Behind Next's /sign basePath both are
# wrong, so point the client and Better Auth at /sign/api/auth.
python3 - "$WORK/signudoc" <<'PY'
import sys
from pathlib import Path

root = Path(sys.argv[1])

def replace(rel, old, new, count=None):
    p = root / rel
    s = p.read_text(encoding="utf-8")
    n = s.count(old)
    assert n > 0, f"{rel}: missing {old!r}"
    if count is not None:
        assert n == count, f"{rel}: expected {count} of {old!r}, got {n}"
    p.write_text(s.replace(old, new), encoding="utf-8")

# Expose the base path to client bundles.
replace("next.config.ts",
        "    NEXT_PUBLIC_SIGNUDOC_VERSION: version,\n",
        '    NEXT_PUBLIC_SIGNUDOC_VERSION: version,\n    NEXT_PUBLIC_APP_BASE_PATH: process.env.APP_BASE_PATH || "",\n', 1)

# Next's Link/router apply basePath, but window.location.assign does not.
for rel, old, new in [
    ("src/components/envelopes/prepare-live-shell.tsx",
     "let redirectPath = `/envelopes/${envelopeId}/review`;",
     'let redirectPath = `${process.env.NEXT_PUBLIC_APP_BASE_PATH || ""}/envelopes/${envelopeId}/review`;'),
    ("src/components/envelopes/envelope-detail-shell.tsx",
     "window.location.assign(`/envelopes/${encodeURIComponent(payload.id)}`);",
     'window.location.assign(`${process.env.NEXT_PUBLIC_APP_BASE_PATH || ""}/envelopes/${encodeURIComponent(payload.id)}`);'),
    ("src/components/envelopes/envelope-detail-shell.tsx",
     'payload?.redirectPath ?? "/dashboard"',
     'payload?.redirectPath ?? `${process.env.NEXT_PUBLIC_APP_BASE_PATH || ""}/dashboard`'),
    ("src/components/envelopes/review-shell.tsx",
     "const redirectPath = payload?.redirectPath || `/envelopes/${envelopeId}`;",
     'const redirectPath = payload?.redirectPath || `${process.env.NEXT_PUBLIC_APP_BASE_PATH || ""}/envelopes/${envelopeId}`;'),
    ("src/components/envelopes/signers-shell.tsx",
     "payload.data?.redirectPath ?? `/envelopes/${envelopeId}/prepare`",
     'payload.data?.redirectPath ?? `${process.env.NEXT_PUBLIC_APP_BASE_PATH || ""}/envelopes/${envelopeId}/prepare`'),
    ("src/components/settings/sessions-panel.tsx",
     'window.location.assign("/login")',
     'window.location.assign(`${process.env.NEXT_PUBLIC_APP_BASE_PATH || ""}/login`)'),
    ("src/components/auth/two-step-setup-required.tsx",
     'window.location.assign("/login")',
     'window.location.assign(`${process.env.NEXT_PUBLIC_APP_BASE_PATH || ""}/login`)'),
    ("src/components/setup/setup-shell.tsx",
     'payload?.redirectTo ?? "/dashboard"',
     'payload?.redirectTo ?? `${process.env.NEXT_PUBLIC_APP_BASE_PATH || ""}/dashboard`'),
]:
    replace(rel, old, new, 1)

# Better Auth's own base stays at the site root; Next routes /sign/api/auth
# to the handler. Override the provider's callback to the public /sign path.
replace("src/lib/auth/server.ts",
        "  return betterAuth({\n",
        '  return betterAuth({\n    account: { accountLinking: { enabled: true, trustedProviders: ["sso"], disableImplicitLinking: false, requireLocalEmailVerified: false } },\n', 1)
replace("src/lib/auth/server.ts",
        "                providerId: SSO_PROVIDER_ID,\n",
        '                redirectURI: "https://desk.hackabi.com/sign/api/auth/callback/sso",\n                providerId: SSO_PROVIDER_ID,\n', 1)
replace("src/lib/auth/client.ts",
        "createAuthClient()",
        'createAuthClient({ basePath: "/sign/api/auth" })', 1)

client_files = [
    "src/components/auth/sso-button.tsx",
    "src/components/auth/signup-shell.tsx",
    "src/components/auth/login-shell.tsx",
    "src/components/auth/two-step-setup-required.tsx",
    "src/components/settings/settings-shell.tsx",
    "src/components/settings/sessions-panel.tsx",
]
# Next's basePath does not rewrite string literals, so every client fetch path
# and static asset base must carry /sign itself.
for p in (root / "src/components").rglob("*.tsx"):
    s = p.read_text(encoding="utf-8")
    updated = s.replace('"/api/', '"/sign/api/').replace('`/api/', '`/sign/api/')
    if updated != s:
        p.write_text(updated, encoding="utf-8")
# Public URLs built in shared helpers (signing links, downloads, thumbnails)
# are fetched by the browser too.
for rel in ["src/lib/signing.ts", "src/lib/pdf-thumbnail.ts", "src/lib/envelopes.ts", "src/lib/downloads.ts"]:
    p = root / rel
    s = p.read_text(encoding="utf-8")
    updated = s.replace('`/api/', '`/sign/api/')
    if updated != s:
        p.write_text(updated, encoding="utf-8")
replace("src/lib/pdfjs-client.ts",
        'const PDF_JS_ASSET_BASE = "/pdfjs/5.5.207";',
        'const PDF_JS_ASSET_BASE = `${process.env.NEXT_PUBLIC_APP_BASE_PATH || ""}/pdfjs/5.5.207`;', 1)
replace("src/lib/provider-signing.ts",
        'export const PROVIDER_RETURN_PATH = "/api/signing/provider/return";',
        'export const PROVIDER_RETURN_PATH = `${process.env.NEXT_PUBLIC_APP_BASE_PATH || ""}/api/signing/provider/return`;', 1)
replace("src/lib/branding.ts",
        'export const BRAND_LOGO_PATH = "/api/brand/logo";',
        'export const BRAND_LOGO_PATH = `${process.env.NEXT_PUBLIC_APP_BASE_PATH || ""}/api/brand/logo`;', 1)

for rel in client_files:
    p = root / rel
    s = p.read_text(encoding="utf-8")
    s = s.replace('"/api/auth/', '"/sign/api/auth/')
    s = s.replace("${window.location.origin}/", "${window.location.origin}/sign/")
    s = s.replace("const origin = window.location.origin;", 'const origin = window.location.origin + "/sign";')
    p.write_text(s, encoding="utf-8")
PY

cat > "$WORK/signudoc/Dockerfile.hackabi" <<'DOCKER'
FROM node:24-bookworm-slim AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
# basePath has to be present at BUILD time: Next bakes chunk URLs into its
# flight data and manifests then. Setting APP_BASE_PATH only at runtime makes
# the browser load /_next/... (404) even though the HTML links to /sign/_next,
# which leaves the app unhydrated.
ARG APP_BASE_PATH=/sign
ENV APP_BASE_PATH=${APP_BASE_PATH}
RUN npm run build
# Build-only Turbopack cache; do not bake it into the runtime image.
RUN rm -rf .next/cache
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
