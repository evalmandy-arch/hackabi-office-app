# Slice 1 — DOCX engines inside Suite Writer (superseded by OpenDoc)

> **Engine pivot (2026-11-15).** The Writer DOCX engine was swapped from
> Casual Docs to **OpenDoc** (`CasualOffice/opendoc`, Rust/WASM) — see
> `docs/ENGINE-DECISION.md` and `docs/OPENDOC-PIVOT.md`. The Suite-side
> architecture (Drive storage, `save_docx` with SHA-256 optimistic
> concurrency, `get_file_content` freshness fix) did not change; what
> changed is the engine behind the iframe and its I/O contract.
> This document is the Casual Docs record for that integration.

The first vertical slice of the unified workspace: a real DOCX engine inside the
existing Suite shell, backed by the existing Drive file store. Nothing here
creates a second shell, a second file store, or a second serializer.

## What is wired

| Piece | Path |
|---|---|
| Editor host contract + transport | `server/frontend/src/bridges/editorHost.ts` |
| Lazy isolated bundle loader | `server/frontend/src/bridges/loadIsolatedBundle.ts` |
| Host contract tests | `server/frontend/src/bridges/editorHost.test.ts` |
| Vue page that owns auth + storage | `server/frontend/src/apps/writer/pages/CasualDocument.vue` |
| Route `/writer/docx/:id/:slug?` | `server/frontend/src/apps/writer/routes.ts` |
| Entry point ("Edit in Writer") | `server/frontend/src/apps/drive/pages/OfficeHome.vue` |
| Isolated React 19 bundle | `server/unified_office/editors/docx/` |
| Bundle build (pinned sources + Bun) | `server/unified_office/scripts/build-editor-bundles.sh` |
| Backend endpoints | `server/suite/drive/api/unified.py` |

## Reused upstream code (no forks, no patches)

Source: `CasualOffice/docs@77e9530dc8ae9629399569fae4638214c39f48d3`
(`server/unified_office/upstreams/upstreams.lock.json`), package
`@casualoffice/docs` (MIT, `docx-editor/`), built from source by
`scripts/build-editor-bundles.sh`.

| Upstream export | Used for |
|---|---|
| `DocxEditor` (`components/DocxEditor.tsx`) | the editor component |
| `DocxEditorProps.documentBuffer` | open a DOCX from `ArrayBuffer` |
| `DocxEditorProps.onSave(buffer)` | Cmd/Ctrl+S and the editor's Save button |
| `DocxEditorProps.onChange(document)` | dirty tracking |
| `DocxEditorProps.onError(error)` | error surfacing |
| `DocxEditorProps.onEditorViewReady(view)` | "editable now" signal |
| `DocxEditorRef.save()` → `Promise<ArrayBuffer \| null>` | serialize back to DOCX |
| `@casualoffice/docs/styles.css` | editor stylesheet |
| `@eigenpal/docx-core` (built first) | OOXML parse/serialize engine |

Reused Suite code:

| Existing piece | Used for |
|---|---|
| `suite.drive.api.files.get_file_content` | authenticated byte fetch |
| `suite.drive.api.office._save` | the one atomic storage writer |
| `suite.drive.api.permissions.user_has_permission` | read/write authorization |
| `OfficeHome.vue` | the Writer home that lists real Drive DOCX files |

New code in this slice: the host contract, the bundle loader, the bundle entry,
`unified.py`, the route, and the entry-point button. Everything else is reuse.

## Data flow

1. The user opens Writer and clicks **Edit in Writer** on a `.docx` row.
2. The route resolves the Drive `File` name from the URL.
3. `document_info` checks Drive read permission and returns name, size, hash.
4. The Vue host fetches the bytes through Drive's own `get_file_content`.
5. The bundle mounts `DocxEditor` with those bytes. It never sees a cookie.
6. Save serializes DOCX in the bundle and hands the bytes back to the host,
   which POSTs a multipart `save_docx` that:
   - checks write permission,
   - rejects non-DOCX content (`PK\x03\x04` magic),
   - enforces a 100 MB ceiling,
   - compares `expected_content_hash` (optimistic concurrency),
   - writes atomically through the existing `_save()` path,
   - updates size/hash/modified and commits once.

## Why the bundle is separate

Casual Docs is React 19 + ProseMirror; Suite is Vue 3. Importing it into the
Suite graph would duplicate React and ProseMirror and break token/command
registries. The bundle is built from the pinned commit, emitted to
`server/suite/public/unified/docx/` (served at `/assets/suite/unified/docx/`),
and loaded as an ES module at runtime through one host contract that Sheets and
Slides will reuse.

## Verification

```bash
# 1. build the engine + bundle from pinned sources (needs Bun >= 1.3.14)
cd server/unified_office
bash scripts/build-editor-bundles.sh docx

# 2. build the Suite SPA
cd ../frontend && yarn build

# 3. open a DOCX from Drive
#    /writer/docx/<File name>
```

Checklist — status at the time of writing:

- [x] host contract unit tests pass (`yarn test src/bridges/editorHost.test.ts`,
      5 tests: options object, save forwarding, idempotent dispose, dispose
      failure still clears, mount failure clears and rethrows)
- [x] upstream engine builds from the pin with no patch (`dist/index.mjs`,
      `dist/styles.css`, 221 files, 12 MB)
- [x] the deployed bundle really is the engine: 38 files / 17 MB under
      `/assets/suite/unified/docx/`, entry `editor.js` re-exporting the main
      chunk (a code-split lib build, not a stub — an 88-byte entry is expected)
- [x] **backend proven on real documents** — `scripts/verify-unified-api.py`,
      21/21 checks on three real DOCX files (`Statement (1).docx` 1 MB,
      `Hackabi_FMC_IT_Support_SLA (2).docx`, `Cover Letter.docx`):
      `document_info` matches the row, `save_docx` stores new bytes atomically,
      the stored file is byte-identical to what was sent, a stale
      `expected_content_hash` is refused, non-DOCX content and empty bodies are
      refused, and a user without Drive permission gets `PermissionError`
- [x] **the editor renders and round-trips a real document in the browser**
      (2026-11-15, `office.hackabi.com`): opened a seeded `.docx` through
      `/writer/docx/:id`, typed a sentence, pressed Save, and the stored file
      gained exactly that sentence (`word/document.xml` grew by one
      `w:t` run; every other part byte-identical). Two editor-side defects
      were fixed by that test: the host sent an **empty** CSRF header
      (`window.frappe.csrf_token` doesn't exist in this shell;
      `window.csrf_token` does), and one click issued **two** uploads
      (`DocxEditorRef.save()` also fires `onSave`), now collapsed into one
      in-flight write.
- [x] **round-trip, part level** — `scripts/docx-part-diff.py` vs the original
      on disk: 12 parts, 8 identical, 4 bookkeeping (`docProps/core.xml` gained
      one `dcterms:modified`) and one content part changed (`word/document.xml`,
      the edit). No part loss; see `docs/DOCX-CORPUS.md` class 1. The engine's
      fidelity over the rest of the corpus is still unmeasured.
- [x] **`get_file_content` no longer serves stale private bytes** — the
      endpoint emitted `Cache-Control: public, max-age=3600`; an editor could
      therefore mount a pre-save revision while `document_info` reported the
      post-save hash. Sectored now: `max_age=0` for readers, `max-age=3600`
      only for downloads; the page also fetches the document with `no-store`.
- [x] `.docx` only — `save_docx` refuses non-DOCX content, empty bodies and
      anything over 100 MB before touching storage (verify-unified-api.py)
- [ ] two browsers: the first save wins, the second gets the conflict message
- [x] the existing `/writer/w/:id` and `/office` paths are untouched — the new
      route is additive and the entry point is opt-in per file

### One contract detail worth knowing

`File.content_hash` is an **opaque revision token**. Frappe writes an md5 for a
file that has never been edited; the atomic `_save` replaces it with a SHA-256.
Both are only ever compared for equality, so this is harmless — but no caller
may parse it or assume an algorithm. `unified.document_info` says so explicitly
because the first version of the verification script wrongly assumed SHA-256.

## Known gaps in this slice

- No offline cache yet; a lost connection fails the save loudly (by design,
  rather than silently discarding).
- No collaboration; the Suite Hocuspocus v4 provider is not wired to a Casual
  Docs v2 client (protocol compatibility is untested).
- No thumbnail/preview regeneration for the edited DOCX.
- Version history is Drive's; the editor does not show a revision list, and
  `_save` overwrites in place.
- Unsupported OOXML parts are the engine's responsibility; a corpus run over
  the full 25-class set has not been performed — only class 1 (plain text
  edit + save + part-diff). So "no silent part loss" is measured once, not yet
  proven everywhere.
- In-editor collaboration: the Suite Hocuspocus v4 provider is not wired to a
  Casual Docs v2 client (protocol compatibility is untested). The bundle
  supports a clean single-writer revision model only: optimistic concurrency
  refuses stale saves, and the UI offers reload.
- Export to PDF still goes through the existing conversion endpoint, not the
  editor's own layout, so a PDF is not guaranteed to match what Writer showed.

## Where builds happen, and why

Two dead ends were hit building this slice, both worth recording so they are
not repeated:

1. **A Windows `vite build` of the SPA stalls.** It sat at 100 % of one core for
   over ten minutes without emitting a file, while the same build takes ~100 s
   in CI. The bundle build (Casual Docs) is fine on Linux only; Bun is not
   installed on Windows.
2. **Building the SPA inside the running backend container is not valid.** The
   image's `apps/suite` predates this slice and is a different revision of the
   app: it has no `src/bridges`, and `OfficeHome.vue` there imports
   `@/components/SuiteLogo.vue` and `@/utils/offline`, which this tree does not
   have. Copying four files in and running `yarn build` fails on those imports.
   The container has the right tooling (Node 24, yarn 1.22, 1.1 GB of
   `node_modules`) but the wrong source.

So: **the SPA is built by CI, and editor bundles by `editors.yml` or by the
bench host.** A shipped asset hash always maps to a commit; nothing is
hand-assembled.
