# Current engines in office.hackabi.com — evaluated for the mobile build

Evaluated 2026-11-16 at commit `fb710f5`. This is the "basis" for the mobile build:
the app is a thin native shell around the deployed Suite SPA; nothing is reimplemented
in the shell. Every engine below runs inside the site today unless marked "planned".

## 1. Office (document) engines

| App | Engine | License | Where it lives | Mobile impact |
|---|---|---|---|---|
| **Writer** (.docx) | **OpenDoc** — `CasualOffice/opendoc`, Rust → WASM, pinned commit `5ac261ce…`, with a byte-I/O patch (`host.io.open` / `host.io.export`, `?hostIo=1`, `export-bytes` event). Served as static assets at `/assets/suite/unified/docx/`; loaded by `apps/writer/components/...` / route `/writer/docx/:id` via the `editorHost` bridge in a sandboxed same-origin sandbox | Apache-2.0 (patch preserved in `patches/opendoc/0001-host-io-contract.patch`) | Deployed, verified in production (round-trip byte check on real `.docx`, 21/21 API checks) | Same origin requirement as web: the editor must be opened at `/writer/docx/:id` on the site, inside the shell's WebView. Works; no touch support yet inside the engine |
| **Sheets** (.xlsx) | **In-house canvas engine** — `apps/sheets/engine`, painters in `apps/sheets/canvas/`, formula engine, pivot, chart overlay, Yjs/Hocuspocus collab (`apps/sheets/collab/*`). Not Univer, not Umo | proprietary (theirs) | Deployed; canvas-painted; **no touch gestures** — below 720px the editor hides behind an "Open on desktop" overlay (`apps/sheets/pages/SheetEditor.vue`) | Real blocker for phone editing. Read/review on phone is feasible but not designed; the blocker must stay until touch selection/vitems land |
| **Slides** (.pptx) | **Adapted Frappe Slides** — `suite.slides.doctype.presentation`, offline copy in IndexedDB via `apps/slides/stores/offlineCopy.js`, service worker (`service-worker.js`) | Frappe Slides licence (check MANIFEST/packages; Frappe Slides is AGPL-3.0) | Deployed | Review/present is the phone-shaped case; editing is a tablet-first job |
| **PDF** | `pdfjs-dist@5.7.284` (Mozilla, Apache-2.0) for in-app preview; Office→PDF conversion server-side through the Converter app | Apache-2.0 / server-side | Deployed | View works on a phone; annotate/fill/sign is not built |
| **Unified Office standalone client** | `unified_office/frontend` — Vue 3 + `@umoteam/editor@11.1.1` (Umo Editor) + `@univerjs/presets@1.4.0`, Capacitor 8 deps already present (`BUILD_TARGET=frappe\|native`) | Umo Editor licence unverified for redistribution — treat as evaluation-only; `@univerjs/*` Apache-2.0 | **Not deployed** — a separate next-gen workspace app in development, not what office.hackabi.com serves | Do not base the mobile shell on it; Umo's mobile product is separate and closed. Reuse its Capacitor ideas only |

## 2. Everything else the phone reaches

| Area | Engine/tech | Phone status |
|---|---|---|
| **Mail** | Suite mail SPA (FCM push via `sw.ts`), phone component tree (`DefaultLayout.vue`, `MobileTabBar.vue`) | Works; phone-first |
| **Calendar** | Suite calendar SPA, phone tab bar | Works; phone-first |
| **Forms** | Suite forms SPA | PWA-marked, usable phone layout |
| **Drive** | Suite drive SPA + previewers (pdf.js) | **No phone layout** — desktop grid into a phone viewport (see `MOBILE-AUDIT.md`) |
| **Meet** | `@mediapipe/*` blur, workadventure noise suppression, SFU via `SFUClient.ts`, tiptap chat | WebView shell grants camera/mic → works inside app |
| **Chat** | **Raven** (`/raven`, server-side PWA, needs `Raven User` role — granted via Admin console) | Web app, not native; acceptable on mobile |
| **Teams** | **Gameplan** (`/g`, server-side) | Same |
| **Admin** | `/admin` console — accounts + app access + `Raven User` role sync | Phone-usable |
| **Collab** | Hocuspocus v4 (`@hocuspocus/provider@4.1.0`) for Sheets/Writer; tiptap↔Yjs | Wire format sensitive; only Sheets is wired today |

## 3. What "use the current engines as the basis" means concretely

1. **One native shell** (Capacitor 8) pointed at `https://office.hackabi.com/suite`.
   No second SPA build, no second file store, no Ionic rewrite of the web apps.
2. **Writers/editors open inside the site**; the shell contributes only:
   deep links (`hackabi://`), "Open with"/"Share" intent filters that upload to
   `suite.drive.api.files.upload_file`, real downloads via `DownloadManager`,
   camera/mic for Meet, and Capacitor push.
3. **Engines stay where they are.** OpenDoc loads from
   `/assets/suite/unified/docx/` as it does on the web; its host-I/O contract is
   origin-bound, so bundling the editor into the app would break byte I/O.
4. **Phone-first gaps are UI gaps, not engine gaps** — except Sheets, whose
   canvas engine has no touch support (blocker documented in `SheetEditor.vue`).
   Do not lift the blocker in this build.
5. **Offline** is already partially present (`src/utils/offline.js`, IndexedDB
   cache + upload queue) and is web-layer behavior — the shell adds nothing here.

## 4. Risks carried into the mobile build

- `desk.hackabi.com` vs `office.hackabi.com`: the previous hand-rolled Android
  shell in this repo pointed at **desk.hackabi.com**; this repo ships **office.hackabi.com**.
- Umo Editor mobile: third-party, closed; exclude from the plan.
- Frappe Slides licence must be confirmed before store distribution.
- Sheets on phone: no fling/pinch/selection today.
- OpenDoc pin/patch is ours to maintain; bumps must re-apply
  `patches/opendoc/0001-host-io-contract.patch` and re-run the corpus gate.

## 5. What this mobile build is (and is not)

**Is**: installable Android app, "Open with"/Share target, deep links, downloads,
camera/mic for Meet, suite-native push, same code path as the web.
**Is not**: offline document editing, a phone Sheets grid, a rebrand of the web
apps, or a new Office engine. Those are separate phases in `MOBILE-DESKTOP-WEB.md`.
