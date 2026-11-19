# Architecture decisions revised after live source inspection

## ADR-REV-001 — Frappe Suite itself is the application shell

**Decision:** extend a fork of `frappe/suite`. Do not ship a separate Unified Office Vue shell as a peer product.

**Reason:** Suite already has a `SUITE_APPS` registry, app switcher, shared router, shared SuiteLayout, Frappe UI submodule and seven lazy app modules. The extra `/unified-office` shell duplicates navigation and breaks the user's “one app” requirement.

## ADR-REV-002 — No duplicate OfficeDocument content store

**Decision:** reuse Writer Document, Sheet/Sheet Snapshot, Drive File and existing Drive file content links. Add only editor-session/envelope metadata where needed.

**Reason:** the earlier prototype's OfficeDocument DocType duplicated content identity and persisted raw JSON separately from the existing application models.

## ADR-REV-003 — React islands are acceptable, but no separate app shell

**Decision:** mount Casual Docs, Casual Sheets, Casual Slides and BlockSuite editor runtimes inside the existing Vue route via controlled same-origin custom elements/React roots. Keep Suite navigation/global chrome in Vue/Frappe UI.

**Reason:** several source editors are React. Rewriting them in Vue would be unnecessary greenfield work. An in-page isolated editor element preserves one product experience without requiring an iframe.

## ADR-REV-004 — Casual Docs Vue wrapper is not ready

**Decision:** use the actual React DocxEditor/CasualEditor component through an explicit React host bridge. Umo is reserved for Notes/Pages.

**Reason:** the inspected Vue `renderAsync.ts` throws a “not yet implemented” error.

## ADR-REV-005 — Separate Univer major/minor forks

**Decision:** keep Sheets and Slides editor bundles isolated at first. Sheets uses Univer 0.25.0 and a custom fork pin; Slides uses 0.24.0 and another fork pin.

**Reason:** mixing both package graphs in one workspace can cause duplicate injection tokens, command registries and incompatible types. A migration to a common version can be a later explicit compatibility project.

## ADR-REV-006 — Collaboration protocol is not assumed compatible

**Decision:** do not connect Casual Office's Hocuspocus v2 clients directly to Frappe Suite's v4 provider/server without integration and wire-protocol tests. Use a separate collaboration backend temporarily if necessary, with Frappe-issued scoped auth and the same Suite UX.

## ADR-REV-007 — One canonical serializer per Office format

**Decision:** only one production writer per DOCX/XLSX/PPTX format. Other source engines can import, validate, render or provide compatibility reports until a corpus demonstrates safe parity.

## ADR-REV-008 — Mobile/desktop wrappers are source reuse, not UI duplication

**Decision:** use Casual Desktop Tauri native code; use Capacitor 8 and selected AFFiNE mobile platform patterns. Both run the Suite frontend and the same editor routes.

## ADR-REV-009 - Signing is a high-trust isolated service

**Decision:** OpenSeal is the primary signing-code candidate but remains pre-alpha. Frappe owns workflow metadata; an isolated signing service owns all cryptography and private keys. Production is gated by independent validation and security review.

## ADR-REV-010 - OpenCalc and OpenPresent get OpenDoc's AI engine, engine-side

**Decision:** the AI assistant is part of each editor engine, not a Suite header feature. `patches/opencalc/ai/` and `patches/openpresent/ai/` each carry fifteen modules, mounted on the engine's own page by one `<script type="module" src="./ai/ai_init.mjs">` tag. OpenDoc's AI platform is reused, not re-invented.

**Reason:** the person is looking at a grid or a slide when they want help with it; a dialog in the site chrome would have to re-implement the engine's own selection, write and undo primitives to touch the document at all, and would drift away from them. Keeping the assistant next to those primitives is what makes an answer insertable in one undo step, and it is how OpenDoc already does it.

**What is reused (Apache-2.0, pin `5ac261c`, vendored verbatim — eight files, no edits):** `ai_provider.mjs` (the contract, its limits and request check), `ai_provider_adapters.mjs` (OpenAI-compatible, Azure, Anthropic, host/MCP sampling; SSE streaming over `fetch`), `ai_provider_channel.mjs` (resolution order and budgets), `ai_settings.mjs` (bring-your-own-key dialog, endpoint https/local rules), `ai_edit_mode.mjs`, `radio_group.mjs`, `ribbon_nav.mjs`, `i18n.mjs`; plus `ai_strings.mjs`, an unedited extraction of the `ai.*`/`aiProvider.*` keys from `webapp/locales/en.json`. Provenance table: `THIRD_PARTY_NOTICES/README.md`.

**What is not reused, and what replaces it:** `ai_platform.mjs` is mostly plugin-platform (WebMCP, add-ins) with no counterpart here — the provider-service part is `ai_host.mjs`. `ai_assistant.mjs` and `ai_coeditor.mjs` compile proposals into tracked changes through `aiPreview`/`aiAccept`/`aiTurn*`; neither engine has any AI op in its WebAssembly (`strings …wasm | grep aiTurn` is empty in both), so a redline cannot be an engine object. `ai_panel.mjs` is the transcript/answer surface instead.

**Nothing is written until a button is pressed.** The guarantee OpenDoc gets from a preview card is kept by the same rule its card follows: the answer lands in the transcript, and only an explicit **Insert** calls a write path. Where the engine can rewrite a selection, a separate **Replace** is offered and is never what Insert does. Closing the dock discards everything that was not inserted.

**Write paths are the engines' own primitives, not new spellings of them.** OpenCalc: one block of TSV through `session_paste_tsv` + `draw()`, which the engine records as a single undo step and recalculates for formulas; a protected sheet is refused with the engine's own words. OpenPresent: `text_replace_all` for a body (the whole-body write Outline View uses, so one undo restores the previous text) — appending to the selected text box when there is one, otherwise `insert_shape` for a new text box whose text part is found with `text_hit` at the shape's centre, because `selection.refresh()` can answer one mutation stale.

**Deviations, both deliberate and documented in place:** `HOST_LENDS_MODEL = false` in `ai_host.mjs` — the Suite frames these engines but implements no `aiProvider` channel, so honouring "framed" would delete AI rather than delegate it. `ai.panel.title` is "Assistant" rather than OpenDoc's "Assistant suggestion", because this surface answers questions and has no suggestion card behind it. There is no "AI edits as: Suggestions | Direct" group: these engines have no tracked changes to choose between.

**Wiring and durability:** `build-opencalc.sh` / `build-openpresent.sh` copy `patches/<engine>/ai/` into the served tree and run `scripts/wire-ai-dock.py` (idempotent, fails if the tag cannot be placed), with gates that refuse a build whose page does not mount the dock. `scripts/install-ai-dock.sh` is the development path for the running site. The dock's CSS is a same-origin `<link>` (`ai_dock.css`) rather than an injected `<style>`, because OpenPresent sends `Content-Security-Policy: style-src 'self'`; no module assigns inline `style=`. Theme tokens are read from each engine (`--oc-*` / `--op-*`, dark set included), never guessed.

**Verified:** dock mounts styled on both engines with no console errors; an SSE answer streams, Insert writes, and the document is read back - calc `Item/Qty/Apples 3/Pears 5` with `=B2*2` recalced to 6 and 10, one undo clearing the block, protected sheet refused and `canEdit()` false; deck text box created, appended to, replaced, and one undo restoring the prior body.

## ADR-REV-011 - Sheets frames the engine page, and its dormant flags are live

**Decision:** the Sheets route (`sheets-open-calc` -> `OpenCalcSheet.vue`) frames OpenCalc's own `editor.html?mode=wopi`, driven by `hosts/opencalc/editor-host.js`, instead of the element wrapper `suite.html`. `suite.html` + `suite-host.js` stay built and keep the identical contract as the fallback. The Suite `Sheet` editor's two boot flags (`ai_assist_enabled`, `ai_assist_can_configure`) are now derived in `suite/sheets/boot.py`, and the Hocuspocus path is switched on per site.

**Reason:** Slides and Sheets are meant to be the same product. Slides already frames the engine's page, which is the only document that carries the engine-side AI dock, the presence rail and the branded header; the Sheets route was framing a bare grid, so the assistant that `build-opencalc.sh` already builds and `check.py` already gates was unreachable from the app. Re-implementing the dock against the element would have been a second assistant with a second selection and write path, which ADR-REV-010 exists to prevent.

**What the frame may do:** `?mode=wopi` is OpenCalc's own preset for a host-owned document - `canOpen`/`canSaveAs` false, `ownsFile` true, `chrome: "web"`. That withdraws New/Open/Save/Download at the command layer (not by a prefix list this file maintains) and keeps the branded chrome. `ownsFile` also disables draft autosave: a frame must not recover a copy the host never stored. Suite's Save is still the only write, through `useOfficeEngine.writeBytes` -> `save_xlsx`.

**What the bridge implements:** the same `suiteOffice` messages as `suite-host.js`, over `window.opencalcEditor` - `openBytesAsync`, `wasmApi().session_save()`, `setReadOnly`, `markSaved`, `runCommand`. `dirty` is polled from `isDirty()` (an integer comparison) rather than a new mutation hook, so a missed event cannot leave the Save button clean while the workbook is not.

**AI Assist in the Suite sheet editor:** `ai_assist_enabled` is true only when the `Sheets AI Settings` Single is enabled **and** a provider key is stored (or the keyless `mock`/`demo` model is chosen), exactly the rule the settings dialog applies after a save. It is off on a fresh site; `ai_assist_can_configure` is System Manager, so an admin can turn it on from `File > AI > AI settings` and a non-admin never sees the entry. The engine dock is separate and unchanged: bring-your-own-key, stored on this origin, nothing sent until a question is asked.

**Collaboration:** the Hocuspocus server (`suite/sheets/collab-server`) already exists and authenticates with the Frappe `sid`; nothing needed to be written in it. It is deployed as a **second, office-scoped** service `collab-office` (`container_name: suite-collab-office`, image `suite-collab:v1`) rather than reusing the desk's `suite-collab`, because that container is pinned to the desk bench: `FRAPPE_BASE_URL=http://backend:8000` resolves to the desk backend alias, and Frappe picks the site from the `Host` header, so asking it about `office.hackabi.com` gets a 404. The office instance uses `FRAPPE_BASE_URL=https://office.hackabi.com` (verified reachable from inside the container) so no alias or header juggling leaks into other containers on `frappe_default`. Its route is `location /sheets-collab/` in the frontend template -> `suite-collab-office:1234`, leaving `/collab/` (OpenDoc's relay) and the desk's `/collab` untouched. Site settings: `collab_v2`, `collab_ws_url = wss://office.hackabi.com/sheets-collab`, `collab_server_secret` (shared with the container; the Frappe side compares it with `hmac.compare_digest` and refuses an unset secret).

**Collaboration, what is actually reachable today:** the client half (`useCollaboration.js`) reads `window.frappe.boot.collab_v2` / `collab_ws_url` and authenticates with `frappe.boot.sid`. The Suite shell (`frontend/index.html` -> `www/suite.html`) injects only `window.csrf_token` and `suite_*` globals; it never defines `window.frappe`, so in the SPA those reads are `undefined` and the Hocuspocus branch stays dormant even with `collab_v2` set in `site_config.json`. That branch also only serves the native `Sheet` editor (`/sheets/<sheet>`), and the Sheets home, "New" and the Drive file list all route to the OpenCalc frame (`/sheets/xlsx/<file>`), where collaboration would have to come from OpenCalc's own `?doc=` rooms. Engine-level Sheets rooms are **not** enabled: OpenCalc's relay protocol needs a token mint and a server this deployment does not run, and inventing an unsigned one would be worse than the legacy behaviour. Making the Hocuspocus path real requires either exposing the boot flags to the shell (and a `sid`, which is HttpOnly) or returning native `Sheet` documents to the UI - both are product decisions, not deploy settings, and are left out of this revision on purpose.

**Verified live (QA user, since removed):** frame is `editor.html?mode=wopi` with the full branded ribbon/status; `file.*` commands are exactly `export-as-pdf`, `page-break-here`, `page-setup`, `properties`, `trust-center`, `version-history` (304 commands total); typing into A1 through the formula bar sets `isDirty()`, the parent shows "Unsaved changes"; clicking Suite's Save issues `save_xlsx` (200), the frame reports `markSaved` and `isDirty()` false, and a reload reads A1 back as "Hello from Suite". The AI dock opens on a fresh site in its "No AI provider is set up, so no text is sent anywhere" state, with the BYOK dialog (provider preset incl. `ollama`/`lmstudio`/`vllm`/custom OpenAI-compatible, endpoint, model, key stored on this origin only, Test connection, Forget key). `/sheets-collab/` upgrades 101 through the public host; `load_collab_state` returns 401 with a wrong secret and 200 with the configured one; `/collab?room=` still reaches `opendoc-share`; desk `ping` and `desk.hackabi.com/collab/` both answer 200.

## ADR-REV-012 - The engines own the chrome; Suite owns the Drive write

**Status:** superseded in part by ADR-REV-013 (2026-11-19): the shared
`hosts/settings/` dialog is removed; About now names Hackabi.

**Decision:** the Suite host toolbar in the three engine pages is deleted. Each editor exposes its own actions the way OpenPresent already did - the engine's header QAT (Save / Undo / Redo) and engine-side controls (Share, Comments, Editing, Present, AI dock, ribbon). The Suite page still owns Drive permissions, the conflict check, the reload banner and the beforeunload guard; it no longer draws a header. Doc's Settings dialog is the product's one Settings surface: the same six pages (General, Proofing, AutoCorrect, Saving, AI and add-ins, About) are mounted inside Sheets and Slides by `hosts/settings/`, with a per-engine adapter. Save exists on all three engine headers.

**Why:** the toolbar duplicated every engine's title-bar identity and (in all three) offered buttons the engine itself already carried - Present worked this way, and people who saw the pptx header asked for the same thing in Writer and Sheets. One chrome, one font, one Save, one Share, three surfaces. The same argument applies to preferences: Sheets had a small popover beside the gear and Slides had one backstage page, so one product asked one person to learn three places for one question. The wrapper Vue pages (`OpenCalcSheet` / `OpenDocDocument` / `OpenPresentDeck`) now render only the iframe plus the conflict, loading and error overlays; the titles moved to the engine headers, unchanged.

**What moved and how:**

* **Sheets (OpenCalc)** - engine Save (QAT pin-downs and Ctrl+S) now lands in Drive by patch, `patches/opencalc/0002-suite-save-and-link-share.patch`:
  - `doSaveNative()` defers to `window.__opencalcHostSave({ bytes, name, format })` when the host installs one. The bytes go back through the `suiteOffice` bridge (`{ type: 'bytes', purpose: 'engine-save' }`) and `writeEngineSave()` in `officeEngine.ts` writes them with the same conditional-content-hash POST `save_xlsx` uses. On success the engine `markSaved()`s and the QAT pulse stops; on refusal the sheet stays dirty and the conflict banner shows.
  - The ribbon QAT shows **Save** even in `mode=wopi` (route `file.save`), and its click - like Ctrl+S - goes through `saveAs('native','save')` -> `doSaveNative` -> the host hook. The six `file.download.*` commands stay hidden (`setCommandRules`), so a person can save and cannot export a local copy from inside the host.
  - The engine's **Share** button is here in host pages via `setCapabilities({ canShare: true, canSaveAs: true })`; its dialog was rewritten from server/URL/token triple-fields to the Present shape - name, one **Start sharing** click, server defaulting to same-origin `wss://<origin>/collab`, ack checkbox preserved for `COL-50`, name remembered in sessionStorage. `?doc=` + `?collab=` in a share link joins the room on load (same posture as OpenPresent's `joinFromLink()`); the parent page forwards those query params to the frame.
  - `collab.js` join message now carries `name` so the roster is not anonymous.
* **Writer (OpenDoc)** - `patches/opendoc/0002-header-save-button.patch` adds the `#save` button the engine has always looked up by id (`main.js`'s `saveBtn`, `editor_save.mjs`'s click binding) and never had in its markup. It is a grant, not a document state: `editor_file_open.mjs` shows and enables it only when `HOST_CAPS` holds `save`, which `mode=owner` grants and a narrower mode does not. The engine's Save path (`export-bytes` -> `save_docx`) is unchanged. Share is the engine's header button (requires `OPENDOC_COLLABORATION`, injected by the wrapper, plus `/collab` = opendoc-share), which is the same authenticated room path the anonymous-link flow uses elsewhere.
* **Slides (OpenPresent)** - the QAT Save and Share were already live through `suite-host.js` -> `__openpresentNative.save` -> `save_pptx`; the band was purely duplicated chrome, and it is gone. `patches/openpresent/0001-suite-settings.patch` makes File > Options and an added header gear open the shared Settings dialog.

**The shared Settings dialog (`hosts/settings/`):**

* `settings.mjs` renders the six pages, the footer ("Reset to defaults", "Changes apply as you make them", "Done"), roving-tab keyboard navigation and a focus trap. It is engine-side and reaches the engine only through the adapter (`opencalc.mjs`, `openpresent.mjs`), so it never touches Drive and cannot drift across the frame.
* Each control is real: theme goes through the engine's own theme record (`applyTheme`/`currentTheme`; `view.theme.*` commands and `op.theme`), accent through `applyAccent` / the `--op-accent-*` tokens, language through the engine's catalogue (a build with English alone shows no picker), and the name through `commentAuthor` / `editor.author.js` - the identity comments are signed with.
* A page the engine cannot honour says so in one sentence rather than drawing a dead control: neither engine implements spell/grammar checking or autocorrect, and neither loads add-ins. Draft autosave is off while framed because the host owns the file (`editor.drafts.js`, `initDrafts()`), and the Saving page says that in those words. The AI page reports whether a provider is configured and hands off to the assistant dock's one provider form (never a dialog over a dialog).
* The stylesheet is a same-origin `<link>`, never an injected `<style>` or an inline `style=` attribute: both OpenCalc and OpenPresent send `Content-Security-Policy: style-src 'self'`. Marks are built as nodes (including the gear SVG), not HTML strings.
* `build-opencalc.sh` / `build-openpresent.sh` copy `hosts/settings/` into the engine tree and inject one module tag; `check.py` fails the image if the files or the mount are missing, and if Doc has no `#save`.

**Print:** Suite's Print button is gone with the band. Ctrl+P / File > Print inside each engine still prints the frame; on Sheets and Writer the frame sandbox has no `allow-popups`, so the engine's print window falls back to the blocked popup until that flag is added (an image-rebuild decision, deliberately not taken here).

**Fonts:** every visible glyph in the three editors now comes from the engines' own stylesheet (`--oc-*` / `--op-*` / OpenDoc's tokens). Suite's font stack does not overlay the editors any more. The Settings card is the one Suite-owned surface inside the frame and carries its own local tokens so it cannot inherit an engine's ramp.

**Known limits, stated plainly:**

* OpenCalc rooms are anonymous-credential rooms: the invite link **is** the capability, and anyone signed in to the site can join a room whose key they possess. Drive permissions still decide who can open the file/document; the room carries edits while it lives, never Drive file bytes. This matches OpenPresent's posted model and is weaker than the authenticated DOCX rooms Writer uses.
* Auto-starting a collaboration session from `?collab=` / `?doc=` contradicts OpenCalc's documented "never auto-connect" rule; it is the OpenPresent behaviour the product asked to match, recorded here so posture review can revisit it.
* Sheets and Slides rooms still cannot sync on this deployment: the engines speak OpenCalc's JSON relay protocol, `/collab` is `opendoc-share` (OpenDoc binary frames only), and the OpenCalc collab server plus its token mint are not routed yet. The Share dialog creates the room and reports the room as started, but the socket is dropped by the current handler; the fix is a deployment item, not an engine one, and it is the next item in this revision's plan.
* The engine build in the CI image contains all patches in `patches/<engine>/`; `engines.yml` published tarball builds for audit but is no longer required for deploys (the image carries the assets).

**Verification:** `check.py` gates the host-save hook, the ribbon wait, Doc's Save control, the six-page Settings mount and the OpenCalc/OpenPresent delegation to it. Browser verification of this revision before the engine deploy: no Suite band in any of the three pages; engine chrome and fonts everywhere; Sheets QAT Save reaches `save_xlsx` (200) and reports saved; Present Share creates a room; Writer Share creates a working room. The Settings dialog itself was exercised in a standalone harness (all six pages, roving-tab keyboard navigation, focus trap, theme/accent/reset taking effect, About reading the deployed `build-info.txt`); the in-engine mount is gated by the build and is confirmed in the deploy that follows. Two-browser Sheets/Slides sync remains the deployment item above.




## ADR-REV-013 - About names the organisation in Doc; Sheets and Slides carry no Settings work

**Decision:** the shared `hosts/settings/` dialog is deleted, and Sheets and
Slides gain no Settings surface at all. They keep what their engines ship. In
Sheets that is the gear popover plus `View > Theme` (the display option Excel
and Sheets put in a View menu, with the accent swatches and its chrome chooser);
in Slides it is File > Options (Appearance, Ribbon, Comments). Only Doc's
engine-native Settings dialog is carried, whole apart from its About panel,
which is reworded by `patches/opendoc/0003-about-hackabi.patch`: Organisation
Hackabi, Web office.hackabi.com, Version (filled from the engine's own
`engineVersion()`), Licence Apache-2.0. The hidden `#aboutDialog` shows the
same facts. Nothing Suite-authored is added to Sheets or Slides, and their
engines' own Settings surfaces are not restyled.

**Why:** the shared dialog drew four pages of "this editor does not do that"
(Proofing, AutoCorrect, Add-ins, the AI status line) beside two real ones. Dead
controls are what makes an app look unfinished, and every one of those pages
could only ever be a sentence while the engines lack the feature; the engines
already ship their own Settings surfaces, and good practice requires an honest
About, not a second preferences surface to maintain in a fork. An interim
Sheets gear footer and Slides Options About section were built, then dropped
on the owner's word: no settings UI ships into Sheets or Slides.

**What was removed:** `hosts/settings/`; the Settings gates in `check.py` and
`.github/workflows/engines.yml`; the delegation patches
`patches/opencalc/0003-suite-settings.patch` and
`patches/openpresent/0001-suite-settings.patch`; and the About additions to
Sheets' gear and Slides' File > Options (the `0003-about-hackabi.patch`
OpenCalc patch and the `0001-about-hackabi.patch` OpenPresent patch). Doc's
About gate stays, in `check.py`, since its About carries the organisation line.

**Kept deliberately:** Doc's six pages (real controls); the AI dock; Doc's own
Save button (ADR-REV-012); Doc's organisation About.

**Verification:** the remaining About patch applies in build order after the
existing patches on a clean checkout of the pin; `check.py` gates the
organisation line only in opendoc's `editor.html`. Until a fresh image is built
and the frames render it, the line is gated by the build and CI, not by a
render check.

**Known limits:** the version row shown in Doc's About panel is the engine's
`engineVersion()`, unchanged; there is no per-build id in Sheets or Slides
because they carry no About row at all.

## ADR-REV-014 - Every app is its own destination on web and Android

**Decision:** apps in the workspace are never "taken over". On the web, every
app launch (launcher tiles, the sidebar/apps menu, the phone apps sheet, the
command palette's switch-app rows and palette shortcuts ending in Create)
opens a new browser tab. On Android, each app opens as its own Android task in
Recents, labelled with the app's name ("Home Office — Sheets"), by a per-task
BridgeActivity subclass (`launchMode="standard"`) started with
`FLAG_ACTIVITY_NEW_TASK | FLAG_ACTIVITY_MULTIPLE_TASK` and pinned to its route.
One login session is shared through the WebView cookie store, so the apps run
side by side without re-authentication.

**Mechanism:**
- `server/frontend/src/composables/useAppSwitcher.ts` `openApp()`:
  `window.open(route, '_blank', 'noopener,noreferrer')` on the web;
  `SuiteNative.openApp({ route, name, title })` inside the shell.
- `server/frontend/src/utils/native.ts` `openNativeApp()`: validated bridge to
  the plugin (returns false on the web, which falls back to `window.open`).
- `LauncherView` tiles are plain buttons calling the same helper; palette
  shortcuts (`Compose mail`, `Start instant meet`, `New event`, `New sheet`,
  `New presentation`) open the app in a new destination instead of routing in
  place; `LauncherTile` no longer renders a `RouterLink`.
- `mobile/.../AppTaskActivity.java` builds a per-task `CapConfig` from the
  packaged `capacitor.config.json` (host, error path, plugin config), rather
  than from the static launcher config; `SuiteConfig` reads the per-flavor
  origin (office vs desk), so the tasks use the right site.
- `SuiteNativePlugin.openApp()` validates the route (a single path, no scheme,
  no credentials, 4096 chars max) and starts the task; the Recents label comes
  from `EXTRA_TITLE` via `ActivityManager.TaskDescription`.
- `DownloadBridge` shares the `DownloadManager` cookie-aware handler between
  the launcher and every task; the deep-link contract and the PWA install
  offer are unchanged.

**Verification:** the SPA builds green in CI before this deploys; each app's
rendering at phone width was checked after the image roll ("per-app pass").

**Known limits:**
- Deep links and file shares follow the in-task flow: a cold `Open with` or
  `hackabi://` link opens the app inside the launcher task. Spawning a
  per-app task from an intent needs routing intents into `AppTaskActivity`,
  which is a follow-up.
- The task label is per app, but every task still shows the Home Office launcher
  icon; per-app task icons are the natural next step.
- The PWA path is untouched; the owner's word is that the Capacitor APK is the target.
