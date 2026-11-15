# Slice 1 — Casual Docs inside Suite Writer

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
- [ ] host bundle compiles against the built package
- [ ] `/writer/docx/:id` renders the editor for a real Drive DOCX
- [ ] text edit + Save changes the stored bytes and the hash
- [ ] a second browser that saves first causes the first to get a conflict
- [ ] a user without Drive write permission gets a permission error
- [ ] `.docx` only; other file types are refused by the endpoint
- [ ] the existing `/writer/w/:id` and `/office` paths are untouched

## Known gaps in this slice

- No offline cache yet; a lost connection fails the save loudly (by design,
  rather than silently discarding).
- No collaboration; the Suite Hocuspocus v4 provider is not wired to a Casual
  Docs v2 client (protocol compatibility is untested).
- No thumbnail/preview regeneration for the edited DOCX.
- Version history is Drive's; the editor does not show a revision list, and
  `_save` overwrites in place.
- Unsupported OOXML parts are the engine's responsibility; a round-trip corpus
  has not been run yet, so "no silent part loss" is not proven.
