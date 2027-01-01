# Mobile & App Load Speed (Approach #2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cut `/suite` first-paint requests/bytes and remove OpenDoc's Noto variable font downloads from the critical path of the first mobile Doc open, with static Brotli for SPA assets.

**Architecture:** Host-side static asset optimizations plus small idempotent patches baked via `server/customizations/apply_customizations.sh` and `server/image_setup.py`; live runtime patched with backups and cache-busted asset URLs so browsers fetch the optimized bytes immediately.

**Tech Stack:** Frappe 16.64 SPA (Vite), nginx/Brotli, Service Worker, OpenDoc host build (`/var/www/ho-unified`), Flow launcher bundle, Python customization scripts.

**Spec:** `docs/superpowers/specs/2027-01-01-mobile-editor-load-design.md`

## Global Constraints
- Backup-safe live changes; never run builds/tests on the live VPS; no secret rotations; never print secrets.
- Guard pin stays `sha256:1725b2b8765d03ae9d5efb649e31218614ad98ebee019b321eb7df6f973c84db`; host nginx `.mjs` MIME fix stays.
- No image cutover without explicit approval; every live patch is also baked into the repo for the next release image.
- Every changed static engine asset gets `.br` and `.gz`, and engine URL changes bump the host build id in `/var/www/ho-unified/opendoc/current.json` and `.ho-buildmap`.

## Review Focus
- Returning mobile browsers with immutable-cached older assets must receive new URLs, not stale uncompressed copies — verify via `current.json` build bump and browser resource timings in Task 4/5.
- Service worker `networkFirst` on `/suite` must pick up the trimmed `suite.html` — verify via direct fetch and page preload count in Task 2/5.
- Mobile Noto deferral must not leave documents blank or break desk rendering — verify editor `ready` and font arrival after ready in Task 4/5.
- Static Brotli must not double-compress or break non-Brotli clients — verify `Accept-Encoding: br` and `identity` responses in Task 1/5.
- Flow launcher must keep exactly one host and no console errors after prefetch removal — verify in Task 3/5.

---

### Task 1: Static Brotli for SPA assets

**Files:**
- Modify: `server/image_setup.py`
- Modify: `/etc/nginx/conf.d/frappe.conf` (live frontend container)
- Precompress: `sites/assets/suite/frontend/assets/*` (frontend + backend containers, `.br`)

**Interfaces:**
- Produces: `content-encoding: br` on `/assets/suite/frontend/assets/*.js|css|woff2` when client sends `Accept-Encoding: br`; `identity` still works.

- [ ] **Step 1: Verify Brotli module presence in frontend container**
  Run: `docker exec home-office-office-frontend-1 nginx -V 2>&1 | grep brotli`
  Expected: `ngx_http_brotli_static_module` present. If absent, stop and report before patching.

- [ ] **Step 2: Bake `brotli_static on` in `server/image_setup.py` NGINX_TEMPLATE**
  Add `brotli_static on;` and `brotli_types ...` (js, css, json, svg, wasm, woff2, txt) to the template; idempotent; keep existing `gzip_types` unchanged.

- [ ] **Step 3: Apply to live frontend nginx with backup**
  Backup `/etc/nginx/conf.d/frappe.conf` to `/root/backups/`, add the same directives, `nginx -t`, reload.

- [ ] **Step 4: Precompress SPA assets in both containers**
  For `.js`, `.css`, `.woff2`, `.png`, `.svg` > 2 KB under `/home/frappe/frappe-bench/sites/assets/suite/frontend/assets`, write `<file>.br` with `brotli -q 9 -c`; chown `frappe:root`.

- [ ] **Step 5: Verify headers**
  Run curl with `Accept-Encoding: br` and with `identity` against `/assets/suite/frontend/assets/index-BrHwS-Vp.js`.
  Expected: `200`, `content-encoding: br` and `cache-control: public, max-age=31536000, immutable`; identity returns uncompressed `200`.

- [ ] **Step 6: Commit**
  `git add server/image_setup.py && git commit -m "perf: static brotli for SPA assets"`

---

### Task 2: Trim `/suite` modulepreloads

**Files:**
- Create: `server/customizations/patch_suite_preloads.py`
- Modify: `server/customizations/apply_customizations.sh`
- Modify: `suite.html` (live backend + frontend container copies)

**Interfaces:**
- Consumes: built `suite.html` with 80 `<link rel="modulepreload" ...>` lines.
- Produces: `patch_suite_preloads.py <bench>` keeps only `<link rel="modulepreload">` entries whose basename appears as a static `import` in the entry `<script type="module" src="...">`; keeps main CSS and entry script.

- [ ] **Step 1: Write idempotent patch script**
  Parse entry `index-*.js` top-level static `from "./X.js"` specifiers; remove `<link rel="modulepreload" ...>` lines not in that set; log kept/removed counts; fail if entry script is missing.

- [ ] **Step 2: Test on a copy of live `suite.html` + `index-*.js`**
  Run script against temp bench directory; expected: modulepreload count drops from 80 to ≤ 12, entry script and CSS preserved, second run changes nothing.

- [ ] **Step 3: Wire into `apply_customizations.sh`**

- [ ] **Step 4: Apply to live suite.html in both containers with backups**
  Copy patched file to backend and frontend `/home/frappe/frappe-bench/suite/www/suite.html` (verify actual served path with `find` first), `chown frappe:root`, clear cache.

- [ ] **Step 5: Verify `/suite`**
  `curl -k -H 'Host: desk.hackabi.com' https://127.0.0.1/suite` → ≤ 12 modulepreload lines, entry script present; browser `/suite` renders launcher with one Flow host.

- [ ] **Step 6: Commit**
  `git add server/customizations/patch_suite_preloads.py server/customizations/apply_customizations.sh && git commit -m "perf: trim suite modulepreloads to static imports"`

---

### Task 3: Defer Flow island prefetch on all widths

**Files:**
- Modify: `server/customizations/patch_flow_mobile_dock.py`
- Modify: live `flow_launcher.bundle.js` source + built classic bundle (both containers, new hashed filename, `assets.json`, shared `assets_json` client cache)

**Interfaces:**
- Produces: built launcher script with no `prefetch_island()` call at construction; island loads only on `window.flow.open()`.

- [ ] **Step 1: Update `patch_flow_mobile_dock.py` to remove the `else if (innerWidth >= PHONE_WIDTH) prefetch_island();` line**
  Keep bottom-sheet CSS; idempotent.

- [ ] **Step 2: Apply to live source and built classic bundle with backups**
  Patch `apps/frappe/frappe/public/js/flow_launcher.bundle.js` on backend; in the built classic bundle (currently `flow_launcher.bundle.B847DBBB.js`), replace `this.state.open?this.open({focus:!1,slide:!1}):innerWidth>=j&&P()` with `this.state.open?this.open({focus:!1,slide:!1}):void 0`; publish under fresh sha256-based hashed name into both containers; update `assets.json`; clear `frappe.client_cache.delete_value("assets_json", shared=True)`.

- [ ] **Step 3: Verify**
  New launcher URL in `/suite`, `GET 200`, contains bottom-sheet CSS and no idle prefetch call; `/suite` has one `flow-launcher` host, no console errors; no island JS requested until Flow is opened.

- [ ] **Step 4: Commit**
  `git add server/customizations/patch_flow_mobile_dock.py && git commit -m "perf: load Flow island only when opened"`

---

### Task 4: Defer OpenDoc Noto variable fonts on mobile

**Files:**
- Create: `server/customizations/patch_opendoc_font_defer.py` (or host patch script under `server/unified_office/patches/opendoc/`)
- Modify: `apply_customizations.sh` so the next image build bakes it into the OpenDoc host build
- Modify: live `/var/www/ho-unified/opendoc` (new build id, `current.json`, `.ho-buildmap`, `.br`/`.gz`)

**Interfaces:**
- Consumes: OpenDoc `web_fonts.mjs` / bundled `main.js` font manifest loader.
- Produces: on `innerWidth < 640`, the four Noto variable TTFs (`NotoSans-Variable.ttf`, `NotoSans-Italic-Variable.ttf`, `NotoSerif-Variable.ttf`, `NotoSerif-Italic-Variable.ttf`) are not fetched during initial editor boot; they load after `engine-ready` on idle (`requestIdleCallback`, fallback `setTimeout`); desktop unchanged.

- [ ] **Step 1: Inspect `web_fonts.mjs` and built `main.js` to locate the exact fetch/register gate for those four files**

- [ ] **Step 2: Write idempotent patch script with a local dry-run test against a copy of built `main.js`**
  Expected: mobile gate inserted once; desktop path untouched; JS parses (`node --check`).

- [ ] **Step 3: Apply to live OpenDoc host build under a new content-derived build id**
  Copy current build to new dir, patch `src/main.js`, compute sha256-based 16-hex id, set `current.json` and `.ho-buildmap`, keep prior build dir, precompress all changed/new files (`.br` + `.gz`).

- [ ] **Step 4: Verify cold mobile Doc open**
  In browser resource timings for `/writer/docx/<id>` on a fresh build URL: none of the four Noto TTFs appear in the first 2 s; editor reaches `engine-ready`; Noto files arrive afterwards; no console errors. Desktop (`innerWidth >= 640`) still loads Noto normally.

- [ ] **Step 5: Commit**
  `git add <patch script> server/customizations/apply_customizations.sh && git commit -m "perf: defer Noto variable fonts on mobile"`

---

### Task 5: End-to-end verification and handoff

**Files:** none (verification only)

- [ ] **Step 1: Run `bash /opt/home-office/scripts/verify_assets.sh https://desk.hackabi.com`**
  Expected: `failures=0`.

- [ ] **Step 2: Run `bash /opt/home-office/scripts/post_deploy_verify.sh`**
  Expected: `POST-DEPLOY VERIFICATION: PASS`.

- [ ] **Step 3: Check pins and MIME**
  `.env` and guard pin still `1725b2b8…`; host `.mjs` `content-type: application/javascript`.

- [ ] **Step 4: Report measured before/after**
  `/suite` preload count + transferred bytes; OpenDoc first-2s transferred bytes with and without Noto; launcher island deferred; note that next image build carries baked patches.
