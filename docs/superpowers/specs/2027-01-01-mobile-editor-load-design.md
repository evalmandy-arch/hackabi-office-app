# Mobile/app load speed — approach #2

## Intent and why
Editors (especially Writer/OpenDoc) and the Home Office app feel sluggish on mobile. Server delivery is already fast (<45 ms static Brotli, ~25–70 ms APIs); the remaining cost is client transfer plus parsing/compiling on a phone CPU.

Measured cold-load costs:
- `/suite`: 89 distinct assets / 2.27 MB raw (~500 KB gzip), 80 `modulepreload` hints from Vite.
- OpenDoc build: 18.5 MB Brotli total — 10.37 MB WASM + 4.38 MB Noto variable TTFs (8.7 MB decoded on font registration).
- Sheets: 7.5 MB Brotli (2.54 MB WASM). Slides: 6.5 MB Brotli (6.17 MB WASM).
- Flow island JS/CSS: 357 KB gzip JS, already deferred on phone widths only.

Goal: cut app-open requests/bytes and remove the Noto font downloads from the critical path of the first Doc open on mobile, without changing what documents look like once loaded.

## Goals
1. Serve SPA static assets with static Brotli (no on-the-fly compression) and long-lived cache.
2. Reduce `/suite` first-paint preloads to the entry's actual static imports (~5–10 preloads instead of 80).
3. Defer Flow island prefetch on all widths (load island only when Flow is opened).
4. On mobile, defer OpenDoc's four large Noto variable fonts until after the editor is ready so WASM-bundled Roboto/Caladea/Liberation render first paint; Noto loads in the background for full fidelity.

## Non-goals
- No changes to editor behavior, permissions, AI/document tools, or WASM payloads.
- No prefetching all engines (would spend ~19 MB Brotli of mobile data).
- No image cutover without explicit approval.

## Constraints
- Backup-safe live changes; no builds/tests on the live VPS; no secret rotations.
- Guard pin stays `sha256:1725b2b8…`; host nginx `.mjs` MIME fix remains.
- Every change is also baked into the repo (`server/customizations/`, `server/image_setup.py`) for future release images.
- Every modified static engine asset must be precompressed (`.br` + `.gz`) and cache-busted via a fresh build id.

## Approaches considered
1. **Low-risk universal wins** (#1): static Brotli + preload trim + island prefetch deferral. No visual change; doesn't address 4.4 MB of Noto fonts.
2. **Chosen (#2)**: #1 plus mobile Noto font deferral. Biggest single Doc speed win with brief fallback font on first paint; fidelity catches up in background.
3. **Aggressive** (#3): #2 plus desktop-only engine warmup and service-worker precaching of the active document engine. Extra background bandwidth; deferred.

## Design
- `server/customizations/patch_flow_mobile_dock.py`: remove `prefetch_island()` call from the Flow launcher source (all widths); publish patched built classic bundle under a new hashed filename and clear `assets_json` shared client cache.
- `server/customizations/patch_suite_preloads.py`: parse built `suite.html` and the entry JS's static `import` specifiers; keep `<link rel="modulepreload">` only for those static deps plus the main stylesheet and entry `<script type="module">`; remove lazy app-chunk preloads. Idempotent.
- `server/image_setup.py`: enable `brotli_static on;` and `brotli_types` in the frontend nginx template (baked); live frontend nginx `/etc/nginx/conf.d/frappe.conf` patched with backup.
- Precompress SPA assets (`.br`) in frontend/backend containers and in the image build step.
- `server/unified_office/hosts/opendoc/` host patch (or host-side built `main.js` patch): on `innerWidth < 640`, schedule OpenDoc's Noto variable font fetches via `requestIdleCallback`/delay after `engine-ready`, using the WASM-bundled fallback fonts for first paint; desktop unchanged.
- Bump the OpenDoc host build id, precompress all text/font/WASM files, update `current.json` and `.ho-buildmap`, verify with curl (Brotli headers, sizes) and browser resource timings.

## Verification
- `/suite`: Brotli on SPA JS/CSS, fewer preload requests, DOMContentLoaded/load timings.
- `/suite` and `/writer/docx/<id>`: single Flow launcher host, no island prefetch until Flow opens, no console errors.
- OpenDoc cold Doc open on mobile build: Noto TTFs not in first 2 s of resource timings; WASM `.br` 10.37 MB served static; editor opens and renders; Noto fonts arrive afterwards.
- Existing smoke checks (`verify_assets.sh`, `post_deploy_verify.sh`) remain green.
