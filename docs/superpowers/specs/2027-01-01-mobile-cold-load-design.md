# Mobile cold-load design (round 2)

## Intent and evidence

Approach #2 (static gzip, trimmed `/suite` preloads, no idle Flow island prefetch,
deferred Noto fonts) is live and works, but the phone is still slow. A clean cold
load (caches and service worker cleared) measured on `desk.hackabi.com` on
2027-01-01:

| Path | Wire bytes | Dominant cost |
|---|---|---|
| `/suite` launcher | ~1.25 MB raw / ~0.45 MB compressed, 189 requests, ~0.84 s TLS+TTFB | 38 static preloads, 7 CSS, 3 ~120 KB logo PNGs |
| Writer `.docx` open | **~16.8 MB** compressed | OpenDoc WASM 10.37 MB (62%), 4 Noto variable TTFs 4.38 MB (26%), Roboto+Material Symbols 0.87 MB, dictionaries 0.47 MB, `main.js` 0.36 MB |
| Warm document re-open | **0 bytes** on the wire | all 50 resources from immutable HTTP + SW cache |

So the remaining problem is not nginx or cache headers: it is the amount of data
required to *view* a document, plus launcher first-paint weight.

## Goals / non-goals / anti-goals

- **Goals:** make first app open and first document view fast on a phone over
  4G; keep full editing fidelity when the user asks to edit.
- **Non-goals:** offline editing, iOS, replacing the OpenDoc engine.
- **Anti-goals:** silently degrading desktop fidelity; auto-prefetching 10+ MB
  of WASM on the launcher (already off); re-deploying the live image without
  explicit approval.

## Approaches considered

1. **More static tuning only.** Rejected: assets are already Brotli/gzip-static
   with immutable caching; maximum remaining gain is <1 MB.
2. **View/edit split + on-demand fonts + lighter launcher images (chosen).**
   Avoids the 10.37 MB WASM and 4.38 MB Noto fonts on the common "open and read"
   path, and cuts ~300 KB from launcher first paint. Editing stays one tap away.
3. **Replace or re-architect the document engine.** Rejected as out of scope.

## Workstreams

### 1. Noto fonts strictly on demand (~4.38 MB saved)

`patch_opendoc_font_defer.py` currently defers the four Noto Sans/Serif variable
TTFs until `engine-ready` + idle (~3 s), then loads all of them unconditionally.
Change the mobile (`innerWidth < 640`) branch to **not** schedule them at all on
document open. Instead load them only when the user picks a Noto Sans/Noto Serif
font in the editor UI (a capture-phase `click`/`change` listener matching `/Noto/`),
or if the document triggers `ensureGlyphCoverage` fallback fonts (already handled
by the existing `n()` path with the small script-specific TTFs).

Desktop is unchanged. Bake in `apply_customizations.sh`; restage a fresh live
OpenDoc build ID with `.br`/`.gz` companions and `current.json` + `.ho-buildmap`
updated.

### 2. Light mobile viewer before WASM (~10.37 MB + ~6 MB saved on view)

No server-side Office-to-PDF/HTML renderer exists. Reuse the existing pure
`zipfile` + `lxml` extractor `suite.drive.api.office._file_text` and permission
check `_readable` via a new small whitelisted endpoint
`suite.drive.api.unified.quick_view(file)` returning `{ title, text, truncated }`
for `.docx/.xlsx/.pptx`. It is the same extraction already used by Flow's
`read_document` tool, so no new parser or dependency.

On `<640px` (or coarse pointer), `OpenDocDocumentOffice.vue`, `OpenCalcSheet.vue`
and `OpenPresentDeck.vue` show a fast, readable "Quick view" of that text with
a prominent **Edit** button instead of mounting `editor.html` immediately.
Tapping Edit (or `?edit=1`, or a Flow edit/open intent) mounts the existing
WASM editor exactly as today. Quick view uses plain structured text — not
paginated layout — and is a read-only preview; all editing happens in the full
editor.

Implemented in Vue source + backend endpoint, unit tested, built with Vite
**locally** (never on the live VPS), deployed with backups, precompressed
`.gz`, cache-busted URLs, and baked in the Dockerfile for the next approved
image cutover.

### 3. Shrink the WASM binary — measured, not worth doing

Trial of `wasm-opt` 134 (`-Oz --strip-debug --strip-producers`, with Rust WASM
feature flags) on the actual 28,299,919-byte `casual_doc_wasm_bg.wasm`:
28,230,710 bytes raw / **10,349,028 vs 10,372,650 bytes Brotli — 23 KB (0.2%)**.
Rust `opt-level=z` in `build-opendoc.sh` is already near-minimal. Adding
binaryen to CI would add build risk for 0.2%, so **no change**; recorded here
as a measured decision.

### 4. Trim launcher images (~300 KB raw saved)

`logo-lockup-dark.png` (128,399 B), `logo-lockup-light.png` (125,467 B) and
`app-icon.png` (120,883 B) are Vite-hashed imports from
`server/frontend/src/assets/brand/` with no optimization step. Convert to
optimized WebP (Pillow quality ~82; bench Python already has Pillow 13) and
update the imports in `apps/registry.ts`, `components/SuiteLogo.vue`,
`apps/mail/components/LoginLayout.vue`, `shell/LauncherView.vue`,
`frontend/index.html`, and `public/pwa/suite/manifest.webmanifest` (keep a PNG
icon fallback where required by PWA install). Expected ~375 KB → ~50–80 KB.

## Expected result

- Cold **view** of a Writer doc: ~16.8 MB → **~1–1.5 MB** (no WASM, no Noto).
- Cold **edit** of a Writer doc: ~16.8 MB → **~12.4 MB** (Noto on demand).
- Launcher first paint: ~1.25 MB raw → **~0.9 MB raw / ~0.3 MB compressed**.
- Warm opens stay 0 bytes from cache.

## Constraints

No image re-deploy without explicit approval; no builds or tests on the live VPS;
never print secrets; every live asset change gets a backup, `.br`/`.gz`
companions, a changed URL or build ID, and browser smoke verification.
