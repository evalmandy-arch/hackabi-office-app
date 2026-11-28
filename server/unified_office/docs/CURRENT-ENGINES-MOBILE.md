# Current engines in office.hackabi.com — evaluated for the mobile build

Evaluated 2026-11-16 at commit `fb710f5`. This is the "basis" for the mobile build:
the app is a thin native shell around the deployed Suite SPA; nothing is reimplemented
in the shell. Every engine below runs inside the site today unless marked "planned".

## 1. Office (document) engines

| App | Engine | License | Where it lives | Mobile impact |
|---|---|---|---|---|
| **Writer** (.docx) | **OpenDoc** (CasualOffice/opendoc, Rust → WASM, pin `5ac261ce…`) — served at `/assets/suite/unified/opendoc/` (versioned `editor.html?mode=owner&chrome=-brand,-band.file&hostIo=1`). Host-side read path in `frontend/src/apps/writer/pages/OpenDocDocument.vue`; Save/Share are the engine's header buttons plus a Save row at the top of its ribbon | OpenDoc Apache-2.0 | Deployed, bundle `074273c435ac` (2026-11-28, patches through `0036-ribbon-ux.patch`: anchored ribbon popovers, wider font/size combos, usable font list). current.json exists — `/assets/suite/unified/opendoc/current.json` returns the build id, and the frame URL uses it | Works on phone; `src/phone_chrome.mjs` from the pin handles narrow widths. Touch selection and keyboard avoidance are the engine's own |
| **Sheets** (.xlsx) | **In-house canvas engine** — `apps/sheets/engine`, painters in `apps/sheets/canvas/`, formula engine, pivot, chart overlay, Yjs/Hocuspocus collab (`apps/sheets/collab/*`). Not Univer, not Umo. **Opt-in**: workbooks also open with **OpenCalc** (`CasualOffice/opencalc`, Rust → WASM, pinned commit `88a25229…`, embeddable `<opencalc-sheet>` element) at `/assets/suite/unified/xlsx/` via `/sheets/xlsx/:id` (the `Edit in OpenCalc` button in the Drive list) | proprietary (in-house); OpenCalc Apache-2.0 | In-house: deployed with touch support as of e9b610c — canvas receives `pointer*` events, single-finger pan past a slop scrolls the grid, second finger pinch boosts zoom, long-press (>450 ms) dispatches `contextmenu`. Below 720px the grid and chrome consume the page; the 720px "Open on desktop" blocker was removed. OpenCalc: deployed 2026-11-17 | The in-house engine's selection model and tap-to-edit work on touch via the same handlers as mouse. OpenCalc route is unaltered — desktop-first and unverified on phone; do not treat it as a phone editor yet |
| **Slides** (.pptx) | **Adapted Frappe Slides** — `suite.slides.doctype.presentation`, offline copy in IndexedDB via `apps/slides/stores/offlineCopy.js`, service worker (`service-worker.js`). **Opt-in**: decks also open with **OpenPresent** (`CasualOffice/openpresent`, Rust → WASM, pinned commit `e61277d0…`, desktop-shell hooks `window.__openpresentNative`) at `/assets/suite/unified/pptx/` via `/slides/pptx/:id` (the `Edit in OpenPresent` button) | Frappe Slides licence (check MANIFEST/packages; Frappe Slides is AGPL-3.0); OpenPresent Apache-2.0 | Frappe Slides: deployed. OpenPresent: deployed 2026-11-17 | Review/present is the phone-shaped case; fullscreen presentation fits the phone. Editing is a tablet-first job. The OpenPresent presenter is the phone-shaped open path (it has its own UI). `.stage { touch-action: none }` was added to the OpenPresent frame CSS on 2026-11-19 so the browser does not claim shape drags. Unverified on a device; the slide-element swipe and the ribbon's narrow-width scroll mechanism remain untested on a phone. Frappe Slides advertised on a narrow tab needs a check for ribbon and toolbar overflow; the slide narrower-than-canvas case is unverified |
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
   One install, but **each app inside is its own destination**: on the web every
   launch opens a new tab; inside the shell every app opens as a separate Android
   task pinned to its route (`Home Office — <App>` in Recents), so the user
   minimises, switches between and uses the apps side by side, one login
   session (Capacitor `BridgeActivity` subclass + `FLAG_ACTIVITY_MULTIPLE_TASK`).
   See `mobile/README.md` "Every app is its own destination".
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

## 4a. The three office engines, deployed as static bundles

The owned engines are served from build-addressed directories under
`/assets/suite/unified/<engine>/<build>/`, with `current.json` naming the live
build. The host page reads `current.json` with `no-store` and mounts that build,
so a new build is a new URL and cannot be served from a stale cache.

| Engine | Assets root | Frame entry | Host bridge | In production? |
|---|---|---|---|---|
| OpenDoc (.docx) | `/assets/suite/unified/opendoc/` | `editor.html` | `patches/opendoc/0001-host-io-contract.patch` (frame talks `export-bytes`) | Yes — unversioned fallback (no `current.json` published yet) |
| OpenCalc (.xlsx) | `/assets/suite/unified/xlsx/` | `suite.html` (`<opencalc-sheet>` element) | `hosts/opencalc/` + `frontend/src/utils/officeEngine.ts` | Yes — unversioned fallback (no `current.json` published yet) |
| OpenPresent (.pptx) | `/assets/suite/unified/pptx/` | `editor.html` (injected `suite-host.js`) | `hosts/openpresent/suite-host.js` + `frontend/src/utils/officeEngine.ts` | Yes — unversioned fallback (no `current.json` published yet) |

All three carry the AI dock inside the engine tree (`patches/<engine>/ai/`,
one tag in the page). Sheets and Slides present their engines' own Settings
surfaces unchanged. In Doc the engine-native Settings dialog is shared as before,
with its About panel reworded to the organisation
(`patches/opendoc/0003-about-hackabi.patch`); nothing Suite-authored was added
to Sheets or Slides.

The built trees are not committed; they are produced by `scripts/build-opencalc.sh`
/ `scripts/build-openpresent.sh` (pinned commits from `upstreams/upstreams.lock.json`; OpenCalc additionally takes
the retained-part, host Save/link-Share and Settings-delegation patches at
`patches/opencalc/`, OpenPresent takes the Settings-delegation patch) and copied into `server/suite/public/unified/`
in CI (`engines.yml` for standalone verification, `container.yml` for the image),
so image rebuilds keep them. `scripts/deploy-engine.sh` installs a tarball into
the running containers directly (used for the 2026-11-17 rollout); everything it
places is wiped on container recreation, unlike what the image bakes.

The frame contract (`server/unified_office/hosts/README.md`) is byte-only in both
directions: the engine never sees a token, URL or permission. Saves go through
opt-in routes (`/sheets/xlsx/:id`, `/slides/pptx/:id`), are optimistic-concurrency
checked with `document_info`'s opaque `content_hash`, and are written only by
`save_xlsx`/`save_pptx`, which refuse a file that is not their own.

## 5. What this mobile build is (and is not)

**Is**: installable Android app, "Open with"/Share target, deep links, downloads,
camera/mic for Meet, suite-native push, same code path as the web.
**Is not**: offline document editing, a phone Sheets grid, a rebrand of the web
apps, or a new Office engine. Those are separate phases in `MOBILE-DESKTOP-WEB.md`.
