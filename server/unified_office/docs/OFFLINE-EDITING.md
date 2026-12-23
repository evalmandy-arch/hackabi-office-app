# Offline editing in the Suite

The service worker caches the shell, hashed bundle chunks, engine builds,
`current.json`, pdfcraft assets, GET APIs and file bytes. Editors additionally
keep durable local state because metadata and saves are not ordinary GETs.

## What was added

- `frontend/src/utils/get.ts` — GET form of a whitelisted Frappe method, so
  `document_info`, `collab_access` and `office.list_files` are cacheable.
- `frontend/src/utils/offlineDocuments.ts` — IndexedDB store of the last five
  opened documents (bytes verbatim, no serializer) plus a replay queue for
  saves. Storage persistence is requested on first use.
- `frontend/src/utils/officeEngine.ts` — opens from the local copy when the
  network fails, remembers every successful read and save, and queues writes
  made offline. On `online`, queued saves replay in order with the original
  expected revision. A changed server revision raises the existing conflict
  banner instead of overwriting.
- `apps/pdf/pages/PdfHome.vue` — the same local copy and replay path for PDFs.
- `components/office/OfflineStatus.vue` — the shared "Saved on this device"
  banner with a Sync now button, mounted in Writer, Present, Sheets and PDF.
- `slidesRequests.js` — `/admin` added to `SUITE_PATHS` so the admin app shell
  also opens offline.

## Rules

- Engine bytes are stored verbatim; this is not a second serializer.
- One write path per format (`save_docx`/`save_xlsx`/`save_pptx`/`save_bytes`);
  the queue only delays the call, it never rewrites bytes.
- A queued save keeps the revision it was made against. Replay uses that value,
  so a server-side change produces a conflict rather than a silent overwrite.
- Collaboration rooms are live-only. Offline edits queue locally and replay
  after rejoining the room.

## Verify

Airplane-mode open, edit, save, close, reopen; reconnect and confirm replay;
change the file on the server while offline to see the conflict banner; kill
the app mid-save; check storage quota eviction keeps the five newest documents.
