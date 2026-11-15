# OpenDoc pivot — what changed and why

Status: **in flight 2026-11-15**. The Writer DOCX engine is being swapped
from Casual Docs to **OpenDoc** (`CasualOffice/opendoc` @ `5ac261c`)
per `docs/ENGINE-DECISION.md`.

## What is reused unchanged

Everything about the Suite-side architecture is deliberately *not* re-done:

| Piece | Path | Status |
|---|---|---|
| Drive file store, auth, permissions | `suite.drive.api.unified` (`document_info`, `save_docx`) + `files.get_file_content` | unchanged, 21/21 API checks + round-trip verified |
| Optimistic concurrency | `save_docx` SHA-256 `expected_content_hash` | unchanged |
| `/writer/docx/:id/:slug?` route | `server/frontend/src/apps/writer/routes.ts` | now mounts `OpenDocDocument.vue` |
| `EditorHost` contract | `server/frontend/src/bridges/editorHost.ts` | **not used by OpenDoc** (iframe owns its internals) |
| "Edit in Writer" entry | `OfficeHome.vue` | unchanged |
| The 25-class round-trip corpus | `docs/DOCX-CORPUS.md`, `scripts/docx-part-diff.py` | re-run for OpenDoc |
| Atomic `_save` writer | `suite.drive.api.office` | unchanged |

## What changes

| Piece | Before | After |
|---|---|---|
| Engine | `@casualoffice/docs` React/ProseMirror, bundled as ESM | OpenDoc static site (`editor.html` + WASM), same-origin sandboxed iframe |
| Bytes to editor | transport read → bundle prop | `window.opendoc.execute('host.io.open', [bytes, name])` |
| Bytes to host | bundle → `Transport.write(bytes)` | `execute('host.io.export')` or the editor's own save path, intercepted via `export-bytes` |
| Suite writer page | `CasualDocument.vue` | `OpenDocDocument.vue` |
| Bundle build | `editors/docx/` + `build-editor-bundles.sh` (Bun) | `patches/opendoc/` + `scripts/build-opendoc.sh` (Rust/wasm-pack) |
| Bundle deploy | `deploy-editors.sh` (`unified/docx`) | same pattern, `unified/opendoc` |

## The host-I/O bridge (built in, not upstream yet)

OpenDoc ships an embed whose contract had no document I/O: bytes in via the
visitor's file picker, bytes out as a browser download. A Suite save would
have been a Download button, not a store write. The bridge adds exactly the
two missing commands and one byte-carrying event to the pinned source, as an
upstream-shaped patch:

| Change | Detail |
|---|---|
| `host.io.open` (`requires: open`) | opens bytes the host holds — same code path as File ▸ Open |
| `host.io.export` (`requires: save`) | returns the document bytes on the `execute` result (`value`), mirroring File ▸ Save's exact/preserve fallback |
| `export-bytes` event | emitted by the editor's own save path when `?hostIo=1`, so Cmd/Ctrl+S saves round-trip to the host instead of downloading |
| `?hostIo=1` | host owns storage; the editor shows no File band (`chrome=-band.file`), branding stripped |

Everything is additive: contract v1 unchanged, no existing command's
requirement changes, no field removed. The patch is applied at build time by
`scripts/build-opendoc.sh`; upstreaming it (PR to CasualOffice/opendoc) is a
follow-up.

## What the Suite gets

`/assets/suite/unified/opendoc/<build>/` static assets served same-origin; an
iframe opened with `sandbox="allow-scripts allow-same-origin"` (no downloads, no
modals, no popups) carrying `mode=owner`, `chrome=-brand,-band.file`,
`hostIo=1`, `hostOrigin=<origin>`. The Vue page reads `current.json` to learn
which build to mount, waits for the engine's `engine-ready` boot state, calls
`host.io.open` with the Drive bytes, waits for the document to be painted, and
subscribes `change` (dirty tracking) and `export-bytes` (the editor's save
path) — both flows end at the same `writeBytes()` → `save_docx` with the
expected hash. Conflicts behave exactly as before: `Reload latest` reloads
with no-store bytes.

## Risks

- OpenDoc is pre-1.0; the DOCX corpus is the gate. Until it is green, Casual
  Docs remains deployable (`editors/docx` bundle stays under
  `/assets/suite/unified/docx/`).
- The 25-class round-trip corpus now needs to run on the OpenDoc engine.
- Fidelity fidelity fidelity: OpenDoc's headline is deterministic layout with
  loss reporting; our acceptance is "no unexplained loss on the corpus",
  not "renders pretty".
- Its webapp carries a full marketing site we do not ship (only `editor.html`
  + its runtime deps are copied).

## Build & verify

```bash
# on the build host (inside the /tmp/uo-build/unified_office layout)
bash scripts/build-opendoc.sh            # clones pin, applies patch, wasm-pack
bash scripts/nginx-editor-mime.sh        # .mjs MIME + gzip for the 28 MB wasm
bash scripts/deploy-opendoc.sh <tgz>     # static tree into both containers
# smoke
open https://office.hackabi.com/writer/docx/20e8f1b01a/Owned-Writer-probecfc26c
```

Build measured 2026-11-15 on the aarch64 host: 7m58s end to end, 442 files,
54 MB on disk, `pkg/casual_doc_wasm_bg.wasm` 28,226,210 B raw / 12.9 MB
gzipped. `build-info.txt` records the pin and the patch.

### Two host-level defects found by running it (not by reading it)

| Symptom | Cause | Fix |
|---|---|---|
| "Failed to load module script … MIME type of `application/octet-stream`", editor never boots | nginx's stock `mime.types` has no `.mjs` entry, and the editor's entire runtime is `.mjs` | `zz-mime-mjs.conf` in `conf.d` (`types { application/javascript mjs; }`) |
| 28 MB wasm downloaded at wire speed on every cold visit | `application/wasm` is absent from Frappe's `gzip_types` | add it (and `text/javascript`), `gzip on` already set: 28.2 MB → 12.9 MB |

`scripts/nginx-editor-mime.sh` applies both idempotently and verifies the
`Content-Encoding` header. It must be re-run after a container recreate because
the edit lands in the container's generated `frappe.conf`.

### Three more defects the first successful boot exposed

The MIME fix above was necessary and not sufficient: nginx served `.mjs`
correctly, and the editor still refused to boot in every browser that had
visited the broken build. Three separate causes, all on the host side:

| Symptom | Cause | Fix |
|---|---|---|
| Still `application/octet-stream` after the MIME fix, in that browser only | A cached response cannot be repaired: the file never changed, so nginx answered `304 Not Modified` and the browser reused the **stored** headers, octet-stream included. `ignoreCache` reloads do not evict a stored module response either. | The engine is now served from a build-addressed directory (`opendoc/<build>/`) declared by `opendoc/current.json`, which the host reads with `cache: 'no-store'`. A new build is a new URL — the only thing that reliably evicts. `deploy-opendoc.sh` prunes the old fixed-path tree for exactly this reason. |
| `host.io.open` refused: `capability-withheld`, requires `open` | The page was opened with `mode=edit`, and the `edit` role grants save/download/print/edit/comment/autosave — **not** `open` (`capabilities.mjs`). Only `owner`/`standalone` hold the full set. | `mode=owner`, still composing the branding and File bands away with `chrome=-brand,-band.file`. |
| Engine healthy, chrome interactive, but `host.io.open` never sent and the splash never cleared | The host waited for `session.ping().ready` **before** opening the document, but the session reports ready only after a document has been opened and painted (`noteReady()` in `editor_file_open.mjs`). A deadlock, not a slow boot. | Two signals for two questions: wait for the engine's `engine-ready` boot state (`engine_boot.mjs`) to push bytes in, then wait for `ping().ready` to confirm the document actually parsed. |

A fourth, smaller one while in there: the bytes are handed to the frame's own
`Uint8Array` constructor, because the host page and the frame are separate
realms and the engine's parse path treats its input as one of its own typed
arrays (`isPdfBytes`, wasm-bindgen's array copy).

The lesson recorded for the next engine swap: **prove the contract in the
engine's own tab before blaming the host.** `host.io.open` answered `ok` and
`ping().ready` flipped to `true` when driven directly at
`editor.html?mode=owner&hostIo=1`, which is what separated "the engine cannot
open a DOCX" from "our page asks it wrong" in one step.

### A defect in the server, found by the first save that actually had bytes

The page booted, the document rendered, `host.io.open` and `host.io.export`
both answered, and Save returned nginx's own **500** page — no Frappe error, no
Python traceback, nothing in the Error Log. The nginx error log had the answer:

```
[crit] open() "/var/lib/nginx/body/0000000003" failed (13: Permission denied)
       request: "POST /api/method/suite.drive.api.unified.save_docx?..."
```

`/var/lib/nginx/body` was `nobody:root 700`, so the worker could not buffer a
request body. Everything under `client_body_buffer_size` (16 K) stays in memory
and worked, which is exactly why a 9 KB fixture saved and a 41 KB one did not,
and why it read as a save bug. This is a **platform** defect, not an OpenDoc
one — any upload over 16 K on either site hits it. Fixed by making the nginx
temp paths sticky and world-writable (mode `1777`, the way nginx expects a temp
path to look), which `scripts/nginx-editor-mime.sh` now applies idempotently
alongside the MIME and gzip settings, because all three live in the container.

### Round trip, verified end to end on 2026-11-15

| Step | Result |
|---|---|
| Open the Drive fixture in `/writer/docx/20e8f1b01a/…` | 9,203 B in, 14–20 s cold boot, 2 pages, 367 words |
| Edit through the engine (`insert.nonBreakingSpace`), header | flips to **Unsaved changes** |
| Save through the page's Save button | `save_docx` 200, hash `9d4c4f7f5702…` → `960d8570c05e…`, 41,647 B stored |
| Package fidelity (`docx-part-diff.py`) | 10 parts, 0 lost, 0 added; 9 changed by a different serializer |
| Text fidelity | 2,711 → 2,712 characters: the one inserted character, zero characters lost |
| Second save from a stale page | refused with **"Someone else saved this document"** — the hash check holds |
| Reopen the saved file | 41,647 B, 367 words, no error |

The 9,203 → 41,647 B jump is OpenDoc's own package (fuller styles/fontTable/
settings), not content: the text comparison proves nothing was dropped. The
corpus gate still has to decide whether those rewritten parts are acceptable —
that stays open, it is not claimed here.

`docx-part-diff.py` reported `docProps/` and `word/` as LOST on that lossless
round trip: they are zip **directory entries**, which OpenDoc's writer does not
emit and which are not parts. The tool now skips them (`info.is_dir()`), because
a harness that cries data loss on a clean save trains you to ignore it.

### The picture clipboard (the user's first complaint, closed 2026-11-15)

The engine had no object clipboard: a selected picture refused `edit.copy` and
`edit.cut` with *"Select content to copy"*, and drag-move was page-local only
(`updateObjectMove` rebases on the page where the gesture started). The steps
taken, with the statement document as the test case:

- **`edit.copy`/`edit.cut` now accept an object selection.** The capability
  predicates read `objectSelection.mode === "selected"` alongside the text-range
  check, which is what makes a picture a first-class clipboard subject rather
  than an object that can only be resized or deleted.
- **`copySelection` is object-aware** (`editor_pointer.mjs`): for a picture, it
  writes both the raster and a small HTML comment
  (`<!--opendoc-clipboard-object:…-->`) plus a `text/plain` marker carrying the
  object's size in pixels. External apps paste the picture itself; this editor
  recognises its own paste and restores the original size.
- **`paste` is marker-aware** (`editor_clipboard.mjs`): on `clipboardData`, a
  marker wins over the generic HTML path and inserts at the recorded size; on
  the async `navigator.clipboard.read()` path, the marker path and the native
  image-item path both happen, in that order. Inline paste of the image is the
  engine's own `insertImageFromBlob` — same undo domain, same sizing cap, and
  the same "inserted picture stays selected" rule every insert uses.
- **Cut = copy + delete**, with the same Viewing-mode gate as text cuts. Cut
  refuses (never silently deletes) when the clipboard write fails — a
  deliberately conservative failure, because losing a signature image is worse
  than an unchanged document.
- Native `copy`/`cut` events mirror the same predicate, so Ctrl+C/Ctrl+X works
  for an object selection without any keyboard handling of its own.

Verified on the `Picture clipboard verify` fixture (own Drive copy, not user
data): an object selection enables Copy; a synthetic `copy` event carries the
image and the marker to the clipboard; a `paste` event inserts the picture
("Picture inserted", 259 → 259 words — a picture is not words), and the object
count grows by one. The one gate automation cannot cross is Chrome's transient
user activation: synthetic `navigator.clipboard.write/read` returns "blocked by
the browser", so the real-user key event is the path that counts, and it is not
documented to have changed.

**Not done** (out of scope by engine cost, stated honestly):

- Cross-page **drag** for floating objects stays page-local; the migration path
  for "move to another page" is cut/paste (the clipboard now works) or the
  engine's `moveInlineObject` for *anchored inline* pictures.
- Cut of shapes/textboxes is refused as "Only pictures can be copied for now"
  because no XML carrier for them is exposed on the host path yet.

### A defect in our own patch, caught in the browser

`window.opendoc` never appeared and the splash never left, although every
module returned 200. The cause was temporal-dead-zone: `createPalette(ed,
{ exportDocumentBytesForHost })` was called at line 2884 while the `const` came
from `createSave(ed)` at line 2912, so module evaluation threw a
`ReferenceError` before `window.opendoc = hostSession`. Fixed by exposing it as
a getter on `ed` (`get exportDocumentBytesForHost()`), which is read only after
`createSave` has run. Upstream's `module_seams` ratchet still holds
(`main.js` 2,996 lines, ceiling 2,996).


Verified on 2026-11-15: patch applies clean; `host_contract.test.mjs` and the
contract/parity suite pass with the bridge (including one new fixture for the
`export-bytes` event); the SPA page is `/writer/docx/20e8f1b01a/…`.

## Housekeeping

- `CasualDocument.vue` and `editors/docx/` are kept for now as the fallback
  proof of a working DOCX round trip; they are slated for deletion once the
  OpenDoc path passes the corpus and browser checks.
