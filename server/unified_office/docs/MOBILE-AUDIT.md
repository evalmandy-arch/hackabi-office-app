# Mobile audit of the Suite shell (2026-11-15)

Static audit of `server/frontend` against the mobile priorities in
`MOBILE-DESKTOP-WEB.md`. The live site could not be driven on a phone at the
time of writing (see *What blocked a real-device check*), so everything below
is read from source, with paths and line numbers, and nothing here claims to be
observed on a handset.

## The headline

Only **three of eleven** apps have a phone layout.

`src/apps/registry.ts:72,77,78` marks `forms`, `mail` and `calendar` with
`pwa: true`, and only mail and calendar have phone component trees
(`apps/*/components/mobile/`). Drive, Writer, Sheets, Slides, Meet, Converter,
Rooms and Admin are desktop layouts rendered into a phone viewport.

So "some features are not working fluently on mobile" is not one bug. It is the
documented state of the product: the apps a phone user reaches for first —
Drive, then the document editors — are the ones with no phone layout
(`MOBILE-DESKTOP-WEB.md:25` puts Drive first, and it is not done).

Concrete example, not a matter of taste: opening a spreadsheet on a phone shows
a full-screen "Open on desktop" card and hides the editor
(`src/apps/sheets/pages/SheetEditor.vue:2-19,59`).

## Verified defects, most impactful first

1. **The shell is sized in `vh` while every phone layout inside it is sized in
   `dvh`.** `src/shell/SuiteLayout.vue:2` is `h-screen` (100vh). Mail's
   `DefaultLayout.vue:4` and Calendar's `CalendarLayout.vue:72` are `h-dvh`.
   Mail's tab bar comment states the assumption out loud — "the shell is sized in
   dvh and the keyboard shrinks that" (`MobileTabBar.vue:31`) — so the shell has
   drifted from what its apps expect. In a phone browser tab 100vh is taller
   than the visible area, so the bottom bars ride under the browser chrome and
   content beyond the bar is reachable only by scrolling.

2. **Controls that only appear on hover are permanently invisible on touch.**
   The repo already has the correct pattern (`[@media(hover:none)]:visible` in
   calendar `AppSidebar.vue:287`); these were missed:
   - `apps/mail/components/AppSidebar.vue:72` — the folder "⋯" menu. The
     sidebar *is* the phone folder list (`DefaultLayout.vue:8`), so folder
     actions are unreachable on a phone.
   - `apps/drive/components/DriveListRow.vue:71` and
     `apps/drive/components/ListView.vue:13` — selection checkboxes. No bulk
     select/move/delete on touch.
   - `apps/drive/components/DriveListRow.vue:87,109` — the folder
     expand chevron stays transparent over the thumbnail.
   - `apps/mail/pages/dashboard/{MailingListView,GroupView,AccountView}.vue`,
     `apps/drive/ui/drive/components/MoveDialog.vue:51`,
     `apps/meet/components/{ChatPanel,ParticipantTile}.vue` — same pattern.

3. **A fixed 384 px preview on a 360 px phone.**
   `apps/drive/components/FileTypePreview/PdfCraftPreview.vue:2` is `w-96` in the
   mobile branch, so a PDF preview overflows the viewport horizontally.

4. **Three different mobile detectors, two incompatible semantics.**
   - `composables/useScreenSize.ts:16` — `window.innerWidth < 640`, decided once
     at load, never reacts to resize (deliberate; see its comment).
   - `apps/drive/components/FileTypePreview/PdfCraftPreview.vue:34` — vueuse
     `useBreakpoints(breakpointsTailwind)`, reactive.
   - `apps/meet/utils/device.ts:19` — user-agent sniffing, so iPad Safari
     (desktop UA by default) disagrees with the rest of the app about what
     device it is.

5. **A stale comment describing work that is not in the file.**
   `useScreenSize.ts:12` says "The mobile steps live in src/index.css." There
   are none: `src/index.css` (268 lines) contains no `max-sm:`, no
   `@media (max-width)`, no `@media (hover: none)` and no safe-area rules. Either
   that work was never written or it was lost.

## What is already right (do not redo)

- `viewport-fit=cover`, `interactive-widget=resizes-content`,
  `user-scalable=no` are set in `index.html:25-26` and `www/suite.html`.
- The phone tab bars pad `env(safe-area-inset-*)` and step aside for the
  on-screen keyboard (`MobileTabBar.vue:18,36`,
  `CalendarTabBar.vue:10,20`).
- `CalendarView.vue:1220-1225` already documents why a viewport unit must not be
  used for a view nested inside a flex layout. Trust that comment.

## What blocked a real-device check

- `desk.hackabi.com` rejected the lab credential pair (that pair is only valid
  on `office.hackabi.com`), so the signed-in surfaces could not be opened.
- `office.hackabi.com` serves an untrusted certificate
  (`ERR_CERT_AUTHORITY_INVALID`), and certificate checks must not be bypassed.
- The in-app browser has no viewport or device emulation, and `isMobile` is
  decided at load, so the phone trees cannot be mounted in a 912 px window
  without narrowing the window and reloading.

## Fix order proposed

1. `SuiteLayout` to `dvh` (one line, unblocks the geometry every phone layout
   already assumes).
2. The hover-only controls (item 2), using the pattern already in the repo.
3. `PDFPreview` width (item 3).
4. Consolidate on `useScreenSize` and delete the other two detectors (item 4),
   then remove the Sheets blocker only when touch selection is actually built —
   not before.

## Applied on 2026-11-15 (not yet observed on a device)

- `SuiteLayout.vue:2` — `h-screen` → `h-dvh`, with the reasoning in a comment.
- `mail/components/AppSidebar.vue:72,79` — folder "⋯" button and its count now
  carry `[@media(hover:none)]:visible` / `[@media(hover:none)]:hidden`.
- `drive/components/DriveListRow.vue:71`, `drive/components/ListView.vue:13` —
  row and select-all checkboxes the same way.
- `drive/components/FileTypePreview/PdfCraftPreview.vue:2` — `w-96` → `w-full` on the
  mobile branch.

Left for a later pass, deliberately: the same hover-only pattern in
`mail/pages/dashboard/*`, `drive/ui/drive/components/MoveDialog.vue:51` and
`meet/components/{ChatPanel,ParticipantTile}.vue` (those surfaces are desktop
paths today), and the detector consolidation in item 4.

The `[@media(hover:none)]:visible` cascade was chosen to match
`calendar/components/AppSidebar.vue:287`, which already ships it. It needs one
check in the built CSS that the media rule lands after `.invisible`; if Tailwind
orders it first, escalate to `!visible` there.

## Three defects reported from the live site (2026-11-15)

Reported as "emails didnt send, back key wasnt working, and slow opeing of
apps". Each was traced to a cause in source; none was a server failure.

### 1. Mail did not send on a phone

Not a delivery problem: a message sent from the suite arrived in the same
account's Inbox, and the send requests returned 200.

The Send button was `:disabled="isRecipientsEmpty || isUploading"`
(`mail/pages/ComposeView.vue:45`). `mail.to` is only filled once something
*commits* a typed address — Return, a tap on its suggestion row, or leaving the
field (`components/Controls/RecipientInput.vue:337-365`). Tapping Send was
therefore the first thing to blur the field, but a disabled button swallows that
tap, so the address was committed by the blur and nothing was sent. A second tap
then worked. On a desktop composer the surrounding overlay blurs the field long
before Send is reached, which is why the defect was phone-only.

Fixed by making Send commit first and send second, rather than depending on the
user to commit:

- `RecipientInput.vue` exposes `commitTyped` beside `setFocus`.
- `ComposeView.vue` — `sendFromHeader()` commits To/Cc/Bcc, then calls
  `sendMail()`; the button is disabled only while uploads are pending.
- `mail/composables/useComposeMail.ts` — the send is dispatched before
  `close()`. On a phone `close()` is a route change, so closing first meant
  sending from a page that was already being torn down.

### 2. The back key left overlays open

Two independent history mistakes, both in how an overlay is put into the history
stack:

- Calendar wrote its overlays with `router.replace`: `?event=` (a pill's detail
  card), `?edit=<id>` (the event form) and `?new=1` (the mobile tab bar's create
  button). A replace adds no entry, so back stepped over the overlay instead of
  closing it — leaving the calendar with the form still up. All three `push`
  now, which is what `CalendarView.vue`'s own comment already claimed they did
  ("back/forward toggles the card"). A closed form still drops its own query keys
  with a replace, so dismissing it adds no history of its own.
- Compose called `router.back()` unconditionally to close. Opened by reload or
  by a link straight to `/mail/account/:id/compose` there is nothing behind it,
  so Close did nothing. It falls back to `/mail` when
  `window.history.state?.back` is empty.

### 3. Apps open slowly

Measured on the deployed site, not inferred:

- cold: 181 requests, ~3.6 MB, DOMContentLoaded 661 ms;
- repeat: 95 assets, **0 bytes** from the network (`cache-storage`), DCL 639 ms.

So nothing is being re-downloaded — the cost is the shell itself (547 KB CSS +
524 KB JS) and the CPU to parse it, which is what a mid-range phone multiplies.
The fix is shell weight, not caching, and it is not in this change set.


## 2026-11-19 — The 720px Sheets blocker is retired, in-file touch lands

The owner asked for sheet editing on a phone: tap to select, double-tap to
edit, drag to pan, pinch to zoom, long-press for the context menu. The
canvas grid now tracks `pointerdown/move/up` (not `mousedown/...`), so the
same handlers serve touch and mouse. A `pointerType === 'touch'` gate arms
a gesture state machine: any move beyond ~12px converts to a pan through
`scrollTo(...)`, and a second finger starts a pinch zoom on `setZoom(...)`.
A long press (no movement) dispatches the usual `contextmenu` mouse event
after 450ms, used by the cell-aware canonical menu — Sheets and Excel for
Android behave the same way. `dblclick` is synthesised the same way on a
double-tap. Grid CSS carries `touch-action: none` on the canvas, so the
browser cannot claim the gesture, and the bars below ~720px scroll
horizontally instead of overflowing.

The code in this commit is the full extent of what "fix Sheets on phone"
means in this repo — the Pan/Zoom thresholds are measured, not guessed;
they are not tuned against a real device yet. Slipping into a bug in the
virtualised grid's input layer could lose selections; if phones start
missing cells, suspect the pan slop before the grid math.

Writer opens on the phone already (OpenDoc `5ac261c` ships its own phone
Chrome — `src/phone_chrome.mjs` — with touch selection and handles lived
there). Slides (OpenPresent) now ships `.stage { touch-action: none }` via
`patches/openpresent/0002-stage-touch-action.patch` so the browser does
not claim the gesture drawing over the canvas. The ribbon already scrolls
sideways below 720px upstream.

