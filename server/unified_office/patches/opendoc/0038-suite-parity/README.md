# 0038 Suite chrome parity (Writer → Slides/Sheets)

Adds the shared ribbon token spine (`ribbon.tokens.css`, measured geometry from
OpenPresent/OpenCalc aliased onto OpenDoc's own colour tokens so dark mode and
host theming keep working) and `parity.css` (neutral File backstage rail,
token-driven ribbon/popover geometry, one consolidated phone preset).

Rebuild-time steps (in addition to 0001–0037):
1. Copy `ribbon.tokens.css` and `parity.css` into `webapp/src/`.
2. In `webapp/editor.html`, after `<link href="./src/suite.css" />`, add:
   `<link rel="stylesheet" href="./src/ribbon.tokens.css" />`
   `<link rel="stylesheet" href="./src/parity.css" />`
   (tokens before suite.css, parity.css last).
3. Re-run `scripts/build-opendoc.sh` from pin `5ac261ce…`.

`parity.css` uses `body`-prefixed specificity for the File rail so it beats the
inline host-mode `<style>` injected when `hostIo=1` without using `!important`.

## Mobile parity pass (build fc6df150eab6)

Added `phone_ribbon_shell.mjs` (linked from `editor.html`) — a generic folded-
group adapter for native `.ribbon-panel`s at <=600px that moves each `.rgroup`'s
real controls into a `.suite-ribbon-pop` on tap, so **every desktop tool remains
reachable on mobile**. `parity.css` phone preset additionally:
- re-enables `#ribbonViewToggle` (24x24 collapse control),
- frames the phone band with `--line-strong` border and group separators,
- normalises popover controls to 24-28px uniform rows (Slides parity),
- adds a right-edge fade to the scrollable tab strip (all 12 tabs kept),
- compacts `#draftRecoveryBar` (117px -> 34px) while keeping Dismiss,
- makes `#panelHome .suite-ribbon-groups` horizontally swipeable.

## Popover + tab uniformity fix (build 3bb37d24b172)

User-observed mobile issues: Home popovers stacked controls vertically,
Clipboard/Insert/Font controls overlapped, other tabs did not scroll uniformly,
and no scroll affordance existed for the over-wide folded band.

Fixes in `parity.css` phone preset:
- `.suite-ribbon-pop` is a uniform 360px drawer with `max-height:60vh`, hidden
  scrollbar, and `body .suite-ribbon-pop .rb-row { display: contents; }` so
  desktop multi-row groups flatten into one wrapping 28px grid (Slides parity).
- All native `.fmt`/`.fmt-big`/`.rb-btn`/`.rb-combo` controls in popovers are
  normalized to 28px chips with borders, radius-sm, and zero margin.
- `.ribbon-panel:not(.file-page)` and `#panelHome .suite-ribbon-groups` share
  identical `overflow-x:auto` + hidden scrollbar; `.ribbon::after` adds a
  right-edge fade as a swipe affordance, and `.ribbon-tabs` has the same fade.

## Final mobile polish (build 562d1e547a67)

- `.suite-ribbon-pop` shrinks to fit content (`width:auto; max-width:100vw-16px`)
  with `.rb-items { width:max-content; max-width:100% }` — Undo ~83px, Styles
  ~204px, Clipboard ~322px, Font ~374px, no oversized empty drawers.
- `body .ribbon-panel:not(.file-page) .rgroup.sr-phone-folded { flex: 1 0 42px }`
  overrides `suite.css:671 flex:none` so few-group tabs (Layout: 3x113px)
  expand to fill the band while many-group tabs (Insert/Home) scroll sideways.
- Draw-table picker cells fixed from upstream's `height: var(--h-dense)` (~72px)
  to 24x24 squares on coarse pointers.
- `suite_ribbon.mjs::refresh()` now syncs `.rb-combo-input` disabled/value with
  `#fontSize`, fixing the greyed-out Size field on mobile.

## Slides ribbon parity pass (build 297158d37100)

Added `ribbon_phone_parity.mjs` and `parity.slides_phone.css` (linked from
`editor.html`), and extended `phone_ribbon_shell.mjs`. All phone-only, additive:
- **Insert Table canvas**: `#insertTableMenu` is wrapped in a centered Slides
  "Insert Table" modal — title + Close, `N × M Table` above a 10×8 highlighted
  grid, Columns/Rows + Insert wired to `#tableInsertDialog`, Draw table kept.
  Upstream grid picker and dialog handlers are reused, never cloned.
- **Ribbon Display Options**: the bottom-right band chevron opens Slides' four
  radio choices (Always show Ribbon / Show tabs only / Classic ribbon /
  Simplified ribbon) with tabs-only peek and a 44px icon-only simplified band.
- **Slide right (swipe)**: suppressed upstream's `updateRibbonOverflow()` exile
  of unpinned `.rgroup`s to `⋯` on phones; tabs and bands scroll sideways with
  the upstream trailing fade, no added arrow buttons.
- **Uniform icon weight**: Fluent `.rb-ico` paths keep the sprite's own filled
  weight (`stroke: none`) at Slides' uniform sizes (16px small/header, 24px
  folded tiles & popovers, 18px simplified), with all ribbon text at 400.
- **Scroll stall fix**: guard `#ribbonOverflowMenu.appendChild` on phones so
  upstream's `updateRibbonOverflow()` (ResizeObserver on `.ribbon-body`) cannot
  exile/restore groups in a loop while visualViewport changes during a touch
  scroll.
- **Multi-tool submenus**: folded-group popovers carry a group title and visible
  chip labels for icon-only controls, with a 164px minimum and 374px maximum
  width so every expanded submenu lays out multiple tools per row.

## Web + phone collapse parity (build 70c08a24cecc)

- **Never-empty Web tabs**: `updateRibbonOverflow()` now also returns early in
  `suite-ribbon-simplified` (as well as `phone-mode`), and the simplified band
  scrolls horizontally, so every group stays reachable on Web in both classic
  and simplified layouts (no groups exiled into the hidden `⋯` menu).
- **Slides menu typography**: `.suite-display-item` uses Slides' exact font
  stack and `13px` (`28px` rows on Web, `40px` on phone), normal `400` weight
  with the active choice in `600` accent.
- **Collapse control stays visible**: `#ribbonViewToggle` uses a solid Fluent
  SVG chevron (`#fi-chevron_down` / `#fi-chevron_up`) and moves to the right
  end of the tab strip in "Show tabs only" mode, so the ribbon can always be
  restored; it sits at the band's bottom-right otherwise.

## Slides header parity + enterprise sharing (build 53921a290c2c)

`header_parity.mjs` / `header_parity.css` / `enterprise_share.mjs` are linked
from `editor.html` after the ribbon parity files.

- **Header conformed to Slides**: centred 420x30 `Search (Alt+Q)` command field
  (real command results, Alt+Q shortcut), and the right-end cluster —
  `Comments`, `Editing ▾`, `Share` — as neutral 30px 13px outline buttons in
  the tab row (compact 30px icons in the phone title row). Writer's duplicate
  state chips, Compact/Ribbon switch and settings are hidden.
- **Enterprise sharing (Frappe Drive permissions)**: `#shareBtn` opens a
  Google-Workspace-style Share dialog backed by the already-deployed
  `suite.drive.api.files.update_access`,
  `suite.drive.api.permissions.{get_user_access,get_general_access,get_shared_with_list}`
  and `suite.drive.api.product.{get_users,get_user_groups}` APIs. It supports
  adding people as Viewer / Commenter / Editor, changing or revoking roles,
  general link access (Restricted / Anyone at Hackabi with link / Anyone with
  link) with its own role, and copying the link. Effective permissions are
  reflected in the Editing mode (`Viewing` / `Commenting` / `Editing`) and
  enforced server-side on save.
- **Real-time CRDT relay** (`opendoc-relay` native binary behind `/collab`) is
  still not deployed on this host; file-level sharing and permissions are live.

## Real-time CRDT relay deployment

- Built `opendoc-relay` from pinned `CasualOffice/opendoc@5ac261ce` (`server/`
  crate) with `rust:1.96.0-slim-bookworm` (`cargo build --locked --release -p opendoc-relay`).
- Deployed `opendoc-share:v1` (real binary in `/usr/local/bin/opendoc-relay`,
  `/opt/home-office-src/server/unified_office/share/{app.mjs,lib,atomic.mjs}`),
  env `TENANT_ID=t_office000000`, `SITE_NAME=desk.hackabi.com`,
  `FRAPPE_BASE=http://office-backend:8000`, `PUBLIC_BASE=https://desk.hackabi.com`,
  `COLLAB_PREFIX=/collab`, `COLLAB_KEYS_FILE=/run/secrets/collab-keys.json`
  (tenant Ed25519 public keys from `ho_tenant.collab.public_keys`).
- Normalized site config `collab_signing_keys` from Python dict repr to valid JSON
  so `ho_tenant.collab` can sign grants.
- nginx `/collab` (prefix stripped) forwards HTTP and WebSocket upgrades to
  `127.0.0.1:8100`. Public `https://desk.hackabi.com/collab/healthz` -> 200,
  WS `/collab/rooms/<room>` -> 101 with `opendoc-relay` relaying the journal.

## Meet SFU deployment

- Built `ho-meet-sfu:arm64` from the deployed `suite/meet/sfu-server` source plus
  its sibling `suite/meet/types` (required by `tsc`) on `node:24-bookworm-slim`.
- Seeded `/data/recording-grants.json` via `RecordingGrantPersistenceFile.bootstrap`.
- Container `suite-sfu`: `HOST=0.0.0.0`, `PORT=3000` published on
  `127.0.0.1:3000`, `WEBRTC_ANNOUNCED_IP=141.147.116.245`, UDP `40000-40100`,
  `JWT_SECRET` in `/root/meet-sfu.env` (600), matching site config `sfu_secret`.
- Site config: `sfu_server_url=https://desk.hackabi.com/sfu`, `sfu_server_port=443`.
- nginx `/sfu/` proxies with `/sfu` stripped to `127.0.0.1:3000`, preserving
  WebSocket upgrades (`/sfu/socket.io` -> `/socket.io`).
- Verified: `https://desk.hackabi.com/sfu/health` -> `{"status":"healthy",...}`,
  Socket.IO connect with Frappe `get_sfu_connection_details` JWT -> authenticated,
  two mediasoup workers on UDP 40000/40001.

## Uniform enterprise sharing across Writer, Slides, Sheets

`enterprise_share.mjs` + `enterprise_share.css` are now shared by all three
editor builds (`opendoc/53921a290c2c`, `pptx/f7389f871203`,
`xlsx/c6449bcf5eda`):
- Same Google-Workspace-style Share dialog (add people as Viewer / Commenter /
  Editor, change/revoke roles, general link access with its own role, copy link,
  people with access), backed by the same Frappe `Drive Permission` APIs.
- Slides: `.rb-share` and File ▸ Share with people open the dialog; Editing mode
  reflects effective access (`Editing` / `Commenting` / `Viewing`).
- Sheets: `suite.html` mounts only the grid, so `sheets_share_button.mjs` adds
  the Slides-style neutral Share control and mode indicator; its Share button
  opens the same dialog.
- Drive file id is derived uniformly from `/writer/docx/<id>`,
  `/slides/pptx/<id>`, `/sheets/xlsx/<id>`, or `?file=`.

## Web verification + Slides open-page parity

- Sheets' real document page is `editor.html?mode=wopi` (not `suite.html`), so
  `enterprise_share.mjs` + `enterprise_share.css` were added to `xlsx/editor.html`
  too; its existing `.rb-share[data-oc-proxy="file.share"]` now opens the
  enterprise dialog (`xlsx` build `9eec0ca3fd5f`).
- Slides now loads in host-owned mode like Sheets and Writer: `frameQuery:
  '?mode=wopi'` patched in `OpenPresentDeck.vue` and the built
  `OpenPresentDeck-C3ILX55T.js`, plus `slides_open_page.mjs` marking
  `suite-host-owned` (`pptx` build `9554b9207e8f`).
- Verified in the authenticated Web app (Administrator): Slides invite Viewer →
  `Drive Permission` row `read:1, write:0`; role change and revoke → row removed.
  Sheets general access `site` (Viewer) → `get_general_access` reflected it;
  reverted to `restricted`. Sheets invite/revoke also verified. All test grants
  reverted to restricted/owner-only.

## Slides native Share / reconnecting resolution

- Slides' built-in `?room=` link-room socket speaks OpenCalc's JSON protocol,
  which the `/collab` OpenDoc binary relay rejects (`not an OpenDoc collaboration
  frame`), producing the "Reconnecting..." state and its native Share dialog.
- Slides now always opens the enterprise Share dialog (even on standalone
  `?room=` links, where it shows a Drive-managed notice + Copy link + Done), and
  `slides_open_page.mjs` (loaded before `editor.js`) strips `?room=` so the
  engine never starts the incompatible collab session.
- Builds verified in the authenticated Web app: Writer `d9935bff23d5`,
  Slides `25fd6d61ac11`, Sheets `49c4a5cb784a` — all three show the same
  Share / General access / People with access dialog with real Drive permissions.
