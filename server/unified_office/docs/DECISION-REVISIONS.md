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

**Verified:** dock mounts styled on both engines with no console errors; an SSE answer streams, Insert writes, and the document is read back — calc `Item/Qty/Apples 3/Pears 5` with `=B2*2` recalced to 6 and 10, one undo clearing the block, protected sheet refused and `canEdit()` false; deck text box created, appended to, replaced, and one undo restoring the prior body.

