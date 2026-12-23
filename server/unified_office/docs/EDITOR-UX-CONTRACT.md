# Editor UX contract

Frozen acceptance criteria for Writer, Present, Sheets and PDF. A change that
breaks any line here is a regression, even when the new request did not mention
it. When a request conflicts with this document, surface the conflict before
editing; do not silently reverse an earlier decision.

## Landing

| App | Tile opens | Engine mounted |
| --- | --- | --- |
| Writer | OpenDoc directly, on its File/Open surface | `?start=file&suiteLanding=1` |
| Present | OpenPresent directly, on its File/Open surface | `?landing=1` |
| Sheets | OpenCalc directly, on its File/Open surface | `?landing=1` |
| PDF | pdfcraft directly; Drive deep links load immediately | same-document `data-host="page"` |

No Suite-drawn file-list landing page. No overlay control on top of the engine.

## File ▸ Open (all three WASM editors)

- Shows only formats the engine can open: `.docx/.docm`, `.pptx/.pptm`, `.xlsx/.xlsm`.
- The list comes from `suite.drive.api.office.list_files` and refreshes every
  10 s, on window focus and on reconnect. A file added in Drive appears without
  a page reload.
- One row per Drive file opens it in the matching engine document route.
- A single "Open from this device" row lives **inside** this page. It uploads
  the picked file to Drive first, refreshes the list, then opens it. Drive stays
  the single source of truth; no engine receives raw bytes from a picker.
- Writer and Present draw this page into the engine's Open pane. OpenCalc has
  its own File page (patch `0004-suite-device-open.patch` adds the device row);
  the host keeps its list current through the bridge and routes the engine's
  `suite-drive-open`, `suite-drive-create` and `suite-drive-device` events.
- Bridge messages must carry plain objects. Vue reactive values are Proxies and
  `postMessage` throws `DataCloneError` on them; clone rows before posting.

## Loading and transition

- One `EditorLoading` veil for all editors: opaque, centred label, fades out in
  180 ms once the engine posts `ready`.
- Engine frames stay transparent until `ready`, then fade in. No boot page or
  half-painted engine chrome is ever visible.
- Engines are warmed in the background from the launcher (`current.json`,
  `editor.html`, WASM) so an open starts from cache.

## Shared AI drawer

- One `EditorAiHost` on every editor page, with the app name and `editor` kind.
- Landing pages have no document id: `can-write=false`.
- Document pages pass their Drive id and write adapter; every AI edit requires
  explicit approval and an audit record.

## Do not disturb

Re-verify after every change:

- Frappe SSO at `/ai/` and the admin AI tile (`/ai/`, not `/ai/sso/...`).
- PDF deep link `/pdf?file=<id>` and absence of a download prompt.
- Offline document store, save queue, conflict banner.
- `opendoc-share` as the only collaboration engine.
- Budget/key enforcement in the Suite AI gateway.
- Service worker carries the release's cache name; old caches are dropped on
  activate.

## Release gates

1. Contract tests pass: `yarn test` over `deepLink`, `EditorLoading`, `registry`,
   `staticRoutes`, `OpenDocDocumentOffice`, `service-worker`.
2. `node scripts/bench/check-spa-artifact.mjs server/dist-suite` passes: every
   shell asset exists, the entry exists, and the worker carries the current
   `ASSETS_CACHE_NAME`.
3. Deploy validates the archive before wiping live assets; the pruner keeps
   every asset referenced by `suite.html` plus the full import graph.
4. `bash scripts/bench/verify-release.sh <host>` passes after deploy, then a
   logged-in browser check covers the landing, Open page, device row, loading,
   AI drawer and PDF deep link.
