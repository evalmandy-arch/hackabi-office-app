# T0.0 Discovery — Home Office platform

Date: 2026-12-10 (UTC). Task branch: `docs/t0-discovery` (created from the
deployed HEAD `e508d00` of `office/engine-file-entry`).

**Rule applied:** discover before building. This task changed no application
code. Every claim below came from a command whose output is quoted or
summarised here. Secrets were redacted at source and never printed.

## Source of truth

The live deployment is ahead of the checked-in runbooks: the repo's
`scripts/bench/README.md` still describes `office.hackabi.com`, while the
running compose files route `desk.hackabi.com`. Discovery therefore treats the
**running containers and their compose files on the host** as authoritative,
and records the drift as a finding.

---

## 1. Inventory

### 1.1 Repositories

| Repository | Local HEAD | Branch | Remote |
| --- | --- | --- | --- |
| `C:\Users\DELL\Projects\hackabi-office-app` | `e508d00` | `office/engine-file-entry` (discovery branch `docs/t0-discovery` created from it) | `github.com/evalmandy-arch/hackabi-office-app.git` |
| `C:\Users\DELL\Projects\hackabi-suite-app` | `ada1ec1` | `main` | `github.com/evalmandy-arch/hackabi-suite-app.git` |
| `C:\Users\DELL\Projects\hackabi-suite-web` | `0a236d0` | `main` | `github.com/evalmandy-arch/hackabi-suite-web.git` |

The office repo has four untracked build tarballs at its root
(`opencalc.tgz`, `opendoc.tgz`, `openpresent.tgz`, `ui-fix.tgz`). They are build
artifacts, not source, and are deliberately excluded from this task.

### 1.2 Runtime versions (from `office-backend-1`)

Command: `bash /tmp/discovery_env.sh` inside `office-backend-1`.

| Component | Version | Evidence |
| --- | --- | --- |
| Python | 3.14.10 | `/home/frappe/frappe-bench/env/bin/python --version` |
| Frappe | 16.64.0 | `frappe.__version__`, `apps/frappe/frappe/__init__.py` |
| Node (backend image) | v24.14.0 | `node --version` |
| npm / pnpm | 11.9.0 / 12.28.0 | `npm --version`, `pnpm --version` (Corepack download on first use) |
| MariaDB client | 11.8.6-MariaDB | `mysql --version`; server container `mariadb:11.8` |
| Redis | 8.6-alpine | containers `frappe-redis-cache-1`, `frappe-redis-queue-1`; no `redis-cli` in backend image |
| Build container | Node v22.24.0, Yarn 1.22.22 | `node -v && yarn build` in `node:22-bookworm-slim` (see §3) |
| Traefik | v3.7 | container `frappe-proxy-1` |
| Stalwart | v1.0.0 | container `suite-mail` |
| PostgreSQL | 16-alpine | SignuDoc and AI gateway DB containers |

### 1.3 Frappe apps (from `bench version` and `/sites/apps.txt`)

| App | Version | Commit / branch |
| --- | --- | --- |
| frappe | 16.64.0 | no `.git` in image |
| erpnext | 16.52.1 | no `.git` in image; `sites/apps.json` pins `ade850bbd6a7412e9994a9637d2c5c713771632a` on `v16.52.1` |
| gameplan | 0.1.24 | `a3ea329b8e41d71ab62b698aa8f892e4f09fcb5d` (HEAD) |
| helpdesk | 1.32.0 | `82db245043aa8110fc27d7fc4ff90227fbbec87e` (HEAD) |
| raven | 3.2.0 | `5a5e4c48e477831d82943ba241e20cc9fb6ce578` (HEAD) |
| suite | 0.0.1 | no `.git` in image (local repo this repo's `server/suite/`) |
| telephony | 0.0.1 | `9447577500a25d242088398157b72c654fa34b20` (`develop`) |
| unified_office | 0.1.0 | no `.git` in image (local repo `server/unified_office/`) |

**Drift:** `/sites/apps.json` still records `frappe` as `16.53.0` with a null
commit hash, although the installed version is `16.64.0` (the 2026-12-08
upgrade). The pin file was not updated by the upgrade. The repo declares no
exact Frappe/ERPNext/Python SHA; the only pinned upstreams are in
`server/unified_office/upstreams/upstreams.lock.json`: frappe/suite
`2a50bee8b8e59068ebb6408e25d45a75e727ec5b` (:11), frappe-ui
`4fede41aec287fe629d8d3d2041d06b9dbce1046` (:22), opendoc
`5ac261ceadbb0fa0bcbe729ce3c2e20721756949` (:121), opencalc
`88a25229c47a498e42060d9b01fcc7f45bd08b53` (:133), openpresent
`e61277d00ae43e9b0d7af3b292479ba211e32503` (:144), SignuDoc
`4d16b882ae87a227fccb062a03244a4399473606` (:155). There are **no git
submodules** (no `.gitmodules`).

### 1.4 Deployment topology (from `docker ps`)

Two benches on one host share MariaDB, Redis and Traefik:

- `office-*` (product, image `ghcr.io/evalmandy-arch/hackabi-office-backend:latest`):
  backend, frontend, two queues, scheduler, websocket.
  **Name drift:** `container.yml:38` builds `hackabi-office-backend`, but
  `server/README.md:8,35-37` and every `image:` line in
  `scripts/bench/office-compose.yml` still say `hackabi-suite-backend:latest`.
- `frappe-*` (legacy/desk bench): backend, frontend, queues, scheduler,
  websocket, plus `frappe-onlyoffice-1`.
- Services: `office-signudoc-1` + postgres, `office-tymeslot-1`, `suite-mail`,
  `suite-ai-1` + postgres + redis + nginx proxy, `opendoc-share`, `suite-sfu`,
  WordPress + MariaDB, Traefik.

Only one Frappe site exists in the office bench: `desk.hackabi.com`
(`ls` of directories containing `site_config.json`).

---

## 2. How sites are created today (T0.0 item 3)

There is **no site-provisioning automation** in any of the three repositories.
`grep -rn 'new-site|bench new|site create'` over the office repo returns only
read-only verification scripts (`scripts/bench/verify-office-bench.sh:20`,
`overlay-office.sh:29`, `deploy-assets-office.sh:163`,
`unified_office/scripts/deploy-editors.sh:71`).

The documented procedure is manual:

- `server/README.md:148-156` (office repo) and
  `hackabi-suite-app/server/README.md:143-151` —
  `docker exec frappe-backend-1 bash -lc "cd /home/frappe/frappe-bench && bench new-site office.hackabi.com --db-root-password <root> --admin-password '<password>' --no-mariadb-socket"`,
  followed by `bench --site office.hackabi.com install-app unified_office`.
- `README.md:153-155` — the host is then added by hand to the Traefik frontend
  rule and a DNS `A` record is added manually before a certificate can issue.
- `scripts/bench/README.md:31-33` (office) — the `office_sites` volume was
  populated by cloning the old `frappe_sites` volume and deleting all other
  sites; i.e. site state was copied, not generated.

Consequence: provisioning is not idempotent, not resumable, embeds passwords in
shell history, and ties a public hostname to a site name. This is exactly what
T1.3–T1.5 replace.

---

## 3. How the suite is deployed today (T0.0 item 3, continued)

- Image: `.github/workflows/container.yml` builds
  `ghcr.io/evalmandy-arch/hackabi-office-backend:latest` (arm64).
- SPA: `.github/workflows/spa.yml` installs from `server/yarn.lock`
  (`yarn install --frozen-lockfile`), runs six contract tests (`spa.yml:71-80`),
  then `yarn build` (`vite build && vite build --config vite.sw.config.ts`,
  `server/frontend/package.json:13`). Output is staged as
  `server/dist-suite/{frontend,suite.html,service-worker.js,build-info.txt}`.
- Deploy: a human scps `spa.tgz` to the host and runs
  `sudo bash /tmp/deploy-assets-office.sh /tmp/spa.tgz` (documented at
  `spa.yml:14-18` and `scripts/bench/README.md:57-67`). Engines are deployed
  separately with `/tmp/deploy-engine.sh <engine> <tarball>`.
- Edge routing is **compose labels**, not a separate Traefik config file: no
  `traefik*.yml/yaml/toml` was found under `/home/ubuntu` or `/etc/traefik`.
  Live labels include (host `/home/ubuntu/office-compose.yml`):
  - `:150` `FRAPPE_SITE_NAME_HEADER: $$host` — site resolved from the Host
    header, not from a `X-Frappe-Site-Name` set by the edge (contrast T2.2).
  - `:164-167` (live file; `scripts/bench/office-compose.yml:164` in the repo
    still says `office.hackabi.com`) `Host(\`desk.hackabi.com\`)`.
  - `:170-176` a priority-100 `oauth-token` router that strips HTTP Basic
    `Authorization` before Frappe's token endpoint.
  - `/home/ubuntu/office-apps/office-apps-compose.yml:46-49,64,77,87` —
    `APP_URL`, `BETTER_AUTH_URL`, Traefik route and `forwardAuth` gate all use
    `https://desk.hackabi.com`.
  - `/home/ubuntu/tymeslot/tymeslot-compose.yml:2,4,15,20,31,49` —
    `book.hackabi.com` and `mail.hackabi.com` hardcoded.
  - `/home/ubuntu/ai/ai-compose.yml:49,50,58,68,73` —
    `SESSION_COOKIE_TRUSTED_URL`, `FRONTEND_BASE_URL`, routes and OIDC URLs use
    `desk.hackabi.com`.
  - `opendoc-share` container env: `PUBLIC_BASE=https://desk.hackabi.com`,
    `COLLAB_PREFIX=/collab`, `FRAPPE_BASE=http://backend:8000`.

---

## 4. Hardcoded domains, hosts, ports and absolute URLs (T0.0 item 2)

Every production finding is mapped to the task that removes it. Test fixtures
and third-party provider URLs (Google/Microsoft/GitHub APIs) are intentional
and belong on a reviewed allowlist, not in the fix list.

### 4.1 Frontend / SPA

| Path:line | Literal | Category | Fix |
| --- | --- | --- | --- |
| `server/frontend/src/apps/registry.ts:101` | `https://desk.hackabi.com/sign?auto=1` | launcher link | T0.3 (derive from tenant config) |
| `server/frontend/src/apps/registry.ts:104` | `https://book.hackabi.com/auth/oauth` | launcher link | T0.3, T0.6 |
| `server/frontend/src/utils/native.ts:102` | `['book.hackabi.com']` | native navigation allowlist | T0.6 |
| `server/frontend/src/utils/deepLink.ts:53` | `['office.hackabi.com','desk.hackabi.com']` | deep-link host allowlist | T0.2, T0.6 |
| `server/frontend/vite.config.ts:112` | `commonSiteConfig.default_site \|\| 'localhost'` | dev/build default host | T0.2 |
| `server/frontend/vite.config.ts:241` | `allowedHosts: [defaultSite, 'suite.localhost']` | dev server hosts | T0.2 |
| `server/frontend/src/apps/slides/utils/slidesCaches.js:2-21` | `slides-media`, `slides-api`, `slides-assets-v7`, `suite-shell`, `suite-files` | service-worker cache names | T0.2 (include release version, never tenant) |
| `server/frontend/public/pwa/suite/manifest.webmanifest:7` | `/suite/start` | manifest start URL | OK — relative already; keep (T0.2) |
| `server/frontend/src/boot/config.ts:44` | comment naming `suite.localhost` | dev note | allowlist (dev only) |

CORS: no explicit allow-origin list was found in the SPA or compose files;
Frappe's default origin handling is in use. Cookies: no explicit `Domain=`
attribute was found in the repo, so cookies are host-only by default (to be
confirmed by a browser network-log test in T0.2).

### 4.2 Backend / Python

| Path:line | Literal | Category | Fix |
| --- | --- | --- | --- |
| `server/suite/suite_core/scripts/provision_newapi.py:15,16,53,102,107-109` | `http://127.0.0.1:4140`, `https://desk.hackabi.com/ai/oauth/oidc`, `admin@desk.hackabi.com`, OIDC endpoints | provisioning + OAuth redirects | T0.2, T0.5 |
| `server/suite/suite_core/scripts/newapi_oauth_client.py:6,9` | `desk.hackabi.com`, `/ai/oauth/oidc` | OAuth client | T0.5 |
| `server/suite/suite_core/scripts/configure_suite_newapi.py:3` | `desk.hackabi.com` | site script | T0.2 |
| `server/suite/suite_core/scripts/test_newapi_gateway.py:4` | `desk.hackabi.com` | site script | T0.2 |
| `server/suite/suite_core/desk_admin.py:22,297` | `http://suite-mail:8080` default | service URL | T0.2/T0.4 (runtime config) |
| `server/suite/suite_core/desk_admin.py:571,574,589,591` | `hello@hackabi.com`, `https://hackabi.com` | email template + footer | T0.3 (tenant branding) |
| `server/suite/suite_core/desk_admin.py:769,777` | `http://office-signudoc:3000`, `http://office-tymeslot-1:4000` | service defaults | T0.4 (service discovery) |
| `server/suite/hooks.py:10` | `hello@hackabi.com` | app email | T0.3 |
| `server/suite/suite_core/api/app_release.py:7,34` | `office.hackabi.com`, GitHub release URL | release API | T0.2 |
| `server/suite/suite_core/ai/gateway.py:23,30` | `http://suite-ai-1:3000` | AI gateway URL | T0.4 (shared service) |
| `server/unified_office/scripts/verify-unified-api.py:5,228` | `office.hackabi.com`, `desk.hackabi.com/.../Users/evalmandy@gmail.com` | verification script | T0.2 |

### 4.3 Site config and database records (live)

| Location | Literal | Category | Fix |
| --- | --- | --- | --- |
| `sites/desk.hackabi.com/site_config.json` | `host_name=https://desk.hackabi.com`, `collab_ws_url=wss://desk.hackabi.com/collab`, `sfu_server_url=https://desk.hackabi.com/sfu`, `suite_sign_url=http://office-signudoc:3000`, `suite_tymeslot_url=https://book.hackabi.com`, `suite_mail_domain=hackabi.com` | per-site config with public URLs | T0.3, T0.4 |
| OAuth Client `ies297pml2` | `https://book.hackabi.com/auth/oauth/callback` | OAuth redirect | T0.5 |
| OAuth Client `iesd6pbg8p` | `https://desk.hackabi.com/sign/api/auth/callback/sso` | OAuth redirect | T0.5 |
| OAuth Client `ee9ie5jkji` | `https://desk.hackabi.com/ai/oauth/oidc` | OAuth redirect | T0.5 |
| OAuth Client `us1dm8llbs` | `raven.thecommit.company://oauth` | OAuth redirect (foreign host) | T0.5 |
| Social Login Key `frappe` | `https://desk.hackabi.com/api/method/frappe.integrations.oauth2.openid_profile` | OAuth profile URL | T0.5 |

### 4.4 Mobile app

| Path:line | Literal | Category | Fix |
| --- | --- | --- | --- |
| `mobile/capacitor.config.json:6,8` | `https://desk.hackabi.com/suite`, `allowNavigation` for desk + book | build-time server URL | T0.6 |
| `mobile/android/app/src/main/assets/capacitor.config.json:6,8` | same (built copy) | build-time server URL | T0.6 |
| `mobile/android/app/src/main/java/com/hackabi/office/SuiteConfig.java:19,30,39` | `https://desk.hackabi.com`, `desk.hackabi.com` fallback | native fallback host | T0.6 |
| `mobile/android/app/src/main/java/com/hackabi/office/SuiteNativePlugin.java:45,47` | `https://desk.hackabi.com`, `book.hackabi.com` | native host constants | T0.6 |
| `mobile/android/app/src/main/java/com/hackabi/office/AppTaskActivity.java:34,54` | `https://desk.hackabi.com/suite` default URL | native default | T0.6 |
| `mobile/package.json:5` | description naming `https://desk.hackabi.com/suite` | packaging metadata | T0.6 |

Two categories were checked and produced **no production findings**: explicit
CORS origin lists and explicit cookie `Domain` attributes. Service-worker
registrations (`vite.config.ts:67`, `MailLayout.vue:191,203`) and the PWA
manifest are already root-relative; keep them that way in T0.2.

### 4.5 Additional checked-in findings (compact index)

The tables above are the production-critical set. A full-tree sweep found the
following additional literals. Each is mapped to its fix task; test fixtures,
third-party provider URLs (`github.com`, Google/Microsoft/Yahoo OAuth,
api.openai.com, wasm-pack), local-model BYOK presets
(`patches/opencalc/ai/ai_settings.mjs:43-45` and the openpresent copy), dev-only
`localhost`/loopback listener addresses and the standalone WordPress marketing
site (`server/wordpress/`, apex `hackabi.com`) are on the reviewed allowlist —
the WordPress site is out of suite scope unless tenantization is explicitly
requested.

**Frontend / build config (T0.2, T0.3, T0.6):**
`vite.config.ts:114,120` (`frappeBackendUrl=http://${defaultSite}:${port}`,
`__SITE_NAME__: JSON.stringify(defaultSite)`), `src/env.d.ts:38`,
`src/realtime.ts:17` (`window.site_name || __SITE_NAME__`) — bake bench host into
the artifact; `src/apps/registry.ts:101,104`, `src/utils/native.ts:102`,
`src/utils/deepLink.ts:53` (already in §4.1); `public/pwa/suite/manifest.webmanifest:2`
(`id: /mail` while `start_url: /suite/start` — relative, harmless);
`src/apps/slides/utils/slidesCaches.js:2-21` (cache names, already in §4.1).
`www/suite.py:74-99` already injects tenant-scoped boot values — extend it
rather than adding a new runtime endpoint.

**Email / relay (T0.3, T0.4):**
`server/suite/suite_core/desk_admin.py:571,574,589,591`, `server/suite/hooks.py:10`
(already in §4.2); `server/unified_office/patches/signudoc/0001-smtp-email-driver.patch:223,224,228,239,240`
(`notifications@hackabi.com`, `mail.hackabi.com`, sender/support addresses);
`scripts/bench/.env.apps.example:15-17`; `scripts/bench/.env.tymeslot.example:6-7`;
`server/suite/suite_core/ai/gateway.py:23,30`; `server/suite/suite_core/doctype/suite_ai_settings/suite_ai_settings.json:24`
(default `http://suite-ai-1:4000` — **conflicts** with `gateway.py` port 3000);
`scripts/bench/.env.ai.example:6-10` (provider keys, SecretStore target);
`server/unified_office/services/opendoc-share/app.mjs:28-31`,
`server/unified_office/share/app.mjs:29-32`,
`scripts/bench/recreate-opendoc-share.sh:20,22,27`,
`scripts/bench/litellm-config.yaml:30`; `server/suite/sheets/boot.py:34` is
config-driven (`frappe.conf.get("collab_ws_url")`) — keep as is.

**OAuth (T0.5):**
`scripts/bench/.env.apps.example:36,40`;
`scripts/bench/.env.tymeslot.example:11,16-19`;
`scripts/bench/office-apps-compose.yml:46,49,64,77,87`;
`scripts/bench/build-app-images.sh:139` (Sign callback **baked into the image**);
`scripts/bench/tymeslot-compose.yml:31,49`;
`server/suite/suite_core/scripts/newapi_oauth_client.py:6,9,13-14,22-23`;
`server/suite/suite_core/scripts/provision_newapi.py:15,16,53,102,107-109`;
`scripts/bench/frappe_caldav_credentials.py:5`;
`scripts/bench/provision_tymeslot_caldav.py:144,184`;
`scripts/bench/ai-compose.yml:49` (`SESSION_COOKIE_TRUSTED_URL`);
plus the live DB records in §4.3.

**Infra / scripts (T0.2):**
`scripts/bench/office-compose.yml:1,164`; `scripts/bench/ai-compose.yml:50,58,68,73`;
`scripts/bench/ai-proxy.conf:4,8`; `scripts/bench/tymeslot-proxy.conf:31`
(nginx `sub_filter` with an absolute host); `scripts/bench/find-desk-routes.sh:5`;
`scripts/bench/verify-office-bench.sh:2,9,13,28,40,46` (includes a hardcoded
container IP `172.18.0.24`); `scripts/bench/verify-release.sh:6`; `server/check.py:112`;
`server/unified_office/scripts/deploy-engine.sh:102` (`desk.hackabi.com`) vs
`deploy-opendoc.sh:107` and `nginx-editor-mime.sh:71` (`office.hackabi.com`);
`server/unified_office/scripts/verify-unified-api.py:5,228`;
`server/suite/suite_core/api/app_release.py:7`;
`server/unified_office/patches/opendoc/0003-about-hackabi.patch:18,46,63`
(branding links — also T0.3).

**Mobile (T0.6):** the §4.4 entries plus
`mobile/www/index.html:48` and `mobile/android/app/src/main/assets/public/index.html:48`
(`location.replace('https://desk.hackabi.com/suite')`);
`app/src/main/java/org/hackabi/suite/MainActivity.java:53-57` (legacy WebView
shell, `HOST = "office.hackabi.com"`); `.github/workflows/mobile.yml:4-5,170`;
`mobile/README.md:4,155`; root `README.md:7,87,89,104-105`;
`server/unified_office/docs/CURRENT-ENGINES-MOBILE.md:1,15,33,56-57`.

**Documentation-only host references (T0.2/T0.6 cleanup):** `server/README.md`,
`scripts/bench/README.md`, `server/unified_office/README.md` and
`server/unified_office/docs/*.md` contain many `office.hackabi.com` /
`desk.hackabi.com` strings; they are documentation, not runtime, and are
included here for completeness.

---

## 5. Build reproducibility evidence (T0.0 item 3)

Command (twice, with `sudo rm -rf` of the output directory before each run —
the first non-sudo attempt failed with `Permission denied` on root-owned
assets from an earlier deploy, which is itself a finding about build-dir
ownership):

```bash
sudo -n docker run --rm -v /tmp/spa-build:/work -w /work/server \
  -e NODE_OPTIONS=--max-old-space-size=6144 node:22-bookworm-slim \
  bash -lc 'node -v && yarn build'
```

| Run | Started (UTC) | Exit | Wall time | Files | Manifest SHA-256 | Entry chunk |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-10T13:20:13Z | 0 | 22 s | 461 | `370a2d12dd88b6652ca24252b6f6110be20a0818eaf8c2912df5a9449638182d` | `index-Du0AcO0-.js` |
| 2 | 2026-12-10T13:20:35Z | 0 | 21 s | 461 | `370a2d12dd88b6652ca24252b6f6110be20a0818eaf8c2912df5a9449638182d` | `index-Du0AcO0-.js` |

`diff -u` of the two sorted SHA-256 manifests produced **0 lines**: no
non-deterministic output in the `yarn build` asset set. The only known
non-deterministic file is `dist-suite/build-info.txt`, which the CI staging
step (`spa.yml:118`) adds *after* the build and which contains a UTC timestamp
and the GitHub run ref; it is outside the hashed asset set. No build failures
occurred. Warm (~20 s) and cold builds were not separated here; that comparison
belongs to T0.1 with BuildKit cache mounts.

---

## 6. Installed apps per site and global vs per-site settings (T0.0 item 4)

`bench --site desk.hackabi.com list-apps`:

```
frappe   16.64.0 UNVERSIONED
suite    0.0.1   UNVERSIONED
gameplan 0.1.24  HEAD
raven    3.2.0   HEAD
```

`erpnext`, `helpdesk`, `telephony` and `unified_office` are present in the
image (`sites/apps.txt`) but **not installed** on this site. There is only one
site in the office bench.

Where settings live:

- **Bench-wide / global** (`sites/common_site_config.json`): `db_host=db`,
  `db_port=3306`, `redis_cache`, `redis_queue`, `redis_socketio`,
  `socketio_port=9000`, `chromium_path`. These are infrastructure, not tenant
  configuration, but they are shared by every site on the bench — relevant to
  the dedicated-tier placement decision (T1.1/T5.3). They are set at container
  start by `office-configurator` (`scripts/bench/office-compose.yml:42,47-51`).
  `server/frontend/vite.config.ts:107-120` reads `default_site`,
  `webserver_port` and `socketio_port` from this same file at **build time**,
  baking bench values into the artifact — a direct T0.2 blocker. Other
  bench-wide env: `OFFICE_JWT_SECRET` (`office-compose.yml:22`),
  `SUITE_FRONTEND_SENTRY_DSN` (`server/suite/www/suite.py:61-63`), `GHCR_TOKEN`
  (`app_release.py:57-58`).
- **Per-site file** (`sites/desk.hackabi.com/site_config.json`): the domain and
  service URLs listed in §4.3 plus DB credentials, `encryption_key`, relay and
  SFU secrets. Per-site already, but the *values* are host-specific, so a new
  tenant cannot reuse the artifact.
- **Per-site database (Single DocTypes)**: `Suite AI Settings` has fields
  `enabled, gateway_url, gateway_key, model, allow_user_byok, mcp_enabled,
  monthly_budget_usd`. Being in the site DB it is already isolated; T3.2 must
  still replace the shared gateway key with a per-tenant virtual key.
- **Per-container env**: relay/collab (`opendoc-share`: `PUBLIC_BASE`,
  `COLLAB_PREFIX`, `FRAPPE_BASE`), AI, Sign and Booking all carry the host in
  environment variables, i.e. not in any registry or per-site config. Code
  defaults are hardcoded too: `FRAPPE_BASE`/`SITE_NAME` in
  `server/unified_office/services/opendoc-share/app.mjs:28-31` and
  `server/unified_office/share/app.mjs:29-31`; `FRAPPE_BASE=http://office-backend:8000`
  in `scripts/bench/recreate-opendoc-share.sh:22`. Dev-only
  `VITE_FRAPPE_BASE_URL` is in `server/unified_office/frontend/.env.example:2`.
- **Bench-wide OAuth hazard**: the OAuth clients and Social Login Key in §4.3
  live in the site DB but their redirect URLs are absolute; they must be
  regenerated from each tenant's domain list (T0.5).

---

## 7. Mapping the prompt's Section 3 layout to this repository

| Spec path | Reality |
| --- | --- |
| `apps/ho_control/` | **absent**. Nearest Frappe app is `server/suite/` (`suite` 0.0.1), which already owns Desk admin pages and API. New control plane app must be added. |
| `apps/ho_tenant/` | **absent**. No runtime-config DocType exists; `Suite AI Settings` is the only tenant-scoped Single found. |
| `services/cell_agent/`, `services/orchestrator/` | **absent**. No step framework, job model or signed agent operations. |
| `services/collab_relay/` | Present as the `opendoc-share` container plus `server/frontend/src/apps/sheets/collab-server/` (and `meet` SFU). Not tenant-aware: fixed `FRAPPE_BASE`/`PUBLIC_BASE`. |
| `cli/suitectl/` | **absent**. |
| `infra/docker/` | `scripts/bench/*compose.yml`, `server/Dockerfile`, `server/base-v3.Dockerfile`, `.github/workflows/container.yml`. |
| `infra/traefik/` | **absent** as a config directory; routing lives in compose labels on the host (live copies not committed). |
| `infra/observability/` | **absent**; no Prometheus/Grafana/Loki config found. |
| `mobile/` | `mobile/` (Capacitor 8, Android). |
| `tests/` | No root `tests/`; frontend contracts under `server/frontend/src/**/*.test.ts`, Python scripts under `server/suite/**/scripts/`. |
| `docs/` | Created by this task (`DISCOVERY.md`, `ASSUMPTIONS.md`, `DECISIONS.md`). |

---

## 8. Acceptance check

| Requirement | Status | Evidence |
| --- | --- | --- |
| `DISCOVERY.md` exists | PASS | this file |
| Covers all five T0.0 items | PASS | §1–§6 above |
| Every hardcoded-host finding has a path and a planned fix referencing T0.2–T0.6 | PASS | §4 tables and the compact index in §4.5 give a path and a T0.2–T0.6 mapping; live-only findings cite host files and line numbers |
| Verify, don't assume | PASS | commands and outputs quoted throughout; secrets redacted |
| No application code changed in discovery | PASS | only `docs/` added on branch `docs/t0-discovery` |

## 9. Open risks / follow-ups

1. The checked-in `scripts/bench/README.md` and `office-compose.yml` describe
   `office.hackabi.com`; the live host uses `desk.hackabi.com`. Any future
   automation must read the live registry/config, not those docs.
2. `sites/apps.json` pins Frappe 16.53.0 while 16.64.0 is installed — a
   reproducibility/rollback hazard to resolve in T0.1.
3. The SPA build directory is owned by root; non-root cleanup fails. T0.1 must
   build in an unprivileged, clean workspace or use the CI artifact.
4. A foreign OAuth redirect (`raven.thecommit.company://oauth`) exists in the
   site DB; confirm whether it is still in use before T0.5.
5. No `docs/ASSUMPTIONS.md` capability was found in the repo for the spec's
   control plane, quota, console, backup/restore, isolated relay or billing
   features — see `ASSUMPTIONS.md`.
6. `Suite AI Settings` defaults to gateway port 4000
   (`suite_ai_settings.json:24`) while `gateway.py:23` uses 3000; resolve before
   T0.4 wires per-service discovery.
7. The standalone WordPress marketing site under `server/wordpress/` is
   saturated with the apex domain; it is out of scope unless the platform is
   explicitly extended to tenantized marketing pages.
8. Documentation contradictions to resolve before T0.1: image name
   `hackabi-office-backend` (CI) vs `hackabi-suite-backend` (compose/README);
   one-bench topology (`server/README.md:48-56`) vs two-bench
   (`scripts/bench/README.md:1-18`); Sign router on `desk.hackabi.com` vs
   docs saying "office host"; mobile target `office.hackabi.com/suite`
   (root `README.md`) vs `desk.hackabi.com` (`.github/workflows/mobile.yml`
   header). T0.1 must pin one truth in `DECISIONS.md`.
