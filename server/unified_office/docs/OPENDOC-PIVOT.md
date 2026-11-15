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

`/assets/suite/unified/opendoc/` static assets served same-origin; an iframe
opened with `sandbox="allow-scripts allow-same-origin"` (no downloads, no
modals, no popups) carrying `mode=edit`, `chrome=-brand,-band.file`,
`hostIo=1`, `hostOrigin=<origin>`. The Vue page waits for the editor's
`window.opendoc` session, calls `host.io.open` with the Drive bytes, and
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
# on the build host
bash scripts/build-opendoc.sh            # clones pin, applies patch, wasm-pack
# smoke
open https://office.hackabi.com/writer/docx/20e8f1b01a/Owned-Writer-probecfc26c
```

Verified on 2026-11-15: patch applies clean; `host_contract.test.mjs` and the
contract/parity suite pass with the bridge (including one new fixture for the
`export-bytes` event); the SPA page is `/writer/docx/20e8f1b01a/…`.

## Housekeeping

- `CasualDocument.vue` and `editors/docx/` are kept for now as the fallback
  proof of a working DOCX round trip; they are slated for deletion once the
  OpenDoc path passes the corpus and browser checks.
