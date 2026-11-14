# App-by-app extraction and merge instructions

This is the implementation order for agents. All work is applied to a controlled fork of `frappe/suite`; do not create a second product shell.

## 0. Shared foundation (before any editor merge)

**Reuse from Frappe Suite:** `frontend/src/App.vue`, `frontend/src/shell/SuiteLayout.vue`, `frontend/src/apps/registry.ts`, `frontend/src/router/index.ts`, `frontend/src/boot/session`, Frappe UI submodule, existing user/role/session APIs, notifications and app routing.

**Tasks:**
1. Fork/pin `frappe/suite` and initialize its Frappe UI submodule.
2. Keep current shell/theme/navigation; create common tokens for any imported editor UI.
3. Create `frontend/src/integrations/editor-host/` with a standard mount/unmount/load/save/theme/read-only/session interface.
4. Add test harness to mount React/Custom Element bundles into an existing Vue route without iframe.
5. Ensure every editor gets a short-lived session authorized by Frappe and a canonical Frappe resource identity.
6. Add feature flags so editor changes can be rolled out per tenant and rolled back.

## 1. Drive (retain, extend only)

**Keep:** `frontend/src/apps/drive/**`, `suite/drive/**`, existing `File` records, permission logic, storage/quota handling, upload/download, sharing, versions/activity, S3/WebDAV integrations.

**Extract from GenOffice/OpenDoc/OpenCalc/OpenPresent:** file sniffing, bounded archive/ZIP validation, safe format detection, previews and document compatibility reports where Frappe Drive lacks them.

**Merge:** add editor launch actions to existing Drive file menus and previews. Add MIME/format capabilities registry and compatibility status. Do not create another file/folder database or store full document binaries in a new DocType.

## 2. Writer (keep Suite data; add Casual Docs editor)

**Keep:** `frontend/src/apps/writer/**`, `suite/writer/**`, `Writer Document`, `Writer Doc Version`, `Writer Document Update`, existing HTML/content/settings/collab/versioning and Drive content linkage.

**Extract:**
- Casual Docs `docx-editor/packages/core/src/docx/**` for DOCX parser/serializer.
- Casual Docs `docx-editor/packages/core/src/layout-engine/**` + `layout-painter/**` for paginated rendering.
- Casual Docs React `DocxEditor`, `CasualEditor`, feature map, toolbar/dialogs, comments/track-changes/spell/grammar/AI panels and file-source hooks.
- GenOffice DOCX engine operations, ZIP/OOXML gates, byte-preserving package mutations, diff/preview and AI atomic operations.
- OpenDoc Rust/WASM import/export/render candidate after benchmark.

**Implementation:**
1. Add an editor bundle package from the exact pinned Casual Docs `docx-editor` source; build its core/React packages from source.
2. Provide a host adapter using `Writer Document` as Suite's content identity or a Drive File link for uploaded DOCX. Do not duplicate Writer content under `OfficeDocument`.
3. Map user, comments, track-change author, versions and permissions to Frappe.
4. Reconcile save format: native Suite writer content and real DOCX files must be treated as distinct document types with explicit conversion/format status; never silently turn a DOCX into HTML-only.
5. Keep Casual Docs editor UI within the Writer route; Suite global header, navigation and dialogs remain shared.
6. Add robust DOCX round-trip compatibility report before enabling overwrite on existing files.

**Umo:** register as a separate `Pages`/`Notes` content mode for HTML/JSON rich pages, or reuse selected extensions. Do not claim Umo alone provides Word DOCX fidelity.

## 3. Sheets (keep Suite workbook model; port complete Casual Sheets editor)

**Keep:** `frontend/src/apps/sheets/**`, `suite/sheets/**`, `Sheet`, `Sheet Snapshot`, op-log, sequence and collaboration persistence.

**Extract:**
- Casual Sheets `apps/web/src/UniverSheet.tsx` (full UI composition), `shell/**`, `univer-facade.ts`, `collab/**`, `file-source/**`, `xlsx/**`, `pivots/**`, `charts/**`, `sparklines/**`, `recovery/**`, `version-history/**`, `touch/**`.
- Casual Sheets exact `vendor/univer-revamp` submodule pin and exact Univer 0.25 package graph.
- GenOffice xlsx-gateway and atomic XLSX package operations.
- OpenCalc import/export/formula/OOXML/WASM engine as an independent compatibility/validation candidate.

**Important:** do not use the published `@casualoffice/sheets` SDK alone as if it is the entire editor. The source's own `SDK_ARCHITECTURE.md` says the full editor still resides in `apps/web/src/UniverSheet.tsx` and `apps/web/src/shell/`.

**Implementation:**
1. Add a host wrapper to Casual Sheets which accepts `fileId`, `initialSnapshot`, `theme`, `readOnly`, `sessionToken`, `onSave`, and `onDirty`.
2. Use existing Suite `Sheet`/`Sheet Snapshot`/op-log APIs; add adapter for Casual Sheets FileSource.
3. Keep Casual Sheets' inner formula bar/ribbon where needed, but remove duplicate top-level app navigation/title and use Suite app shell.
4. Do not share the Hocuspocus v2 client with Frappe Suite's v4 server without an explicit protocol test.
5. Benchmark workbook model conversion and native snapshot mapping. Preserve unsupported XLSX parts; create immutable file revisions for downloads.
6. Do not load dream-num Univer 1.4 alongside the Casual 0.25 fork. Pin the fork and versions.

## 4. Slides (keep Suite documents; port Casual Slides UI/features)

**Keep:** `frontend/src/apps/slides/**`, Suite presentation metadata, auth/permissions and Drive linkage.

**Extract:** Casual Slides `apps/web/src/UniverSlide.tsx`, `shell/**`, `pptx/**`, slide themes/layouts/notes/animations/presenter, export/PDF/PNG, importer diagnostics and feature tests. Pin its `univer-revamp` submodule commit (Univer 0.24.0).

**Implementation:**
1. Mount a separately built Slides editor bundle in the existing `/slides` route.
2. Reuse Suite title, navigation, identity, Drive save and sharing.
3. Use its existing PPTX parser/exporter initially; generate compatibility reports.
4. Treat collaboration as off until its own integration tests pass; its README says co-edit is gated/experimental.
5. Evaluate OpenPresent Rust/WASM as a headless import/export/preservation engine. Do not replace the working editor until feature parity is proven.

**Runtime isolation:** Sheets uses Univer 0.25.0; Slides uses 0.24.0. Build separate editor custom elements/bundles and avoid a single deduped Univer dependency graph until versions are deliberately aligned and regression tested.

## 5. PDF Studio

**Keep:** existing Drive preview/download, file permissions, upload and versioning.

**Extract:** GenOffice PDF app and PDFium-based viewing/edit/conversion pipelines, OCR and batch processing operations. Use a separately audited PDF rendering library for web preview. OpenSeal provides signature field/rendering primitives but should not be treated as a complete PDF editor.

**Develop only verified gaps:** PDF page operations, redaction UX, edit text/image, form fill, optimize/compress and conversion only where no safe working engine is reusable. All editing must produce a new version and preserve original bytes.

## 6. Sign (new Frappe-native module + OpenSeal service)

**Reuse:** OpenSeal crates `casual-sign-model`, `pdf`, `crypto`, `fields`, `verify`, `flatten`, `seal`, `audit`, `certificate`, `workflow`, `sdk`, `wasm`, plus server-side secrets/keyd/worker components. Reuse Casual Docs signing appearance/field UX for Writer's signature placement only if licensing and UI tests pass.

**Frappe-native UI:** new route `frontend/src/apps/sign/` and registry entry. Manage envelope, recipient, routing, reusable templates, field placement, reminders, expiry, completion and Drive evidence using Frappe identity/permissions.

**Signing service boundary:** OpenSeal server owns cryptographic PDF sealing, certificate operations, KMS/HSM/PKCS#11 adapter, PAdES signatures, timestamping, revocation evidence, verification and audit evidence. Frappe must never store private signing keys in DocTypes, Redis, browser storage or logs.

**Acceptance:** independently verify PAdES B-B/B-T/B-LT/B-LTA as applicable; tamper detection; multi-signature revision preservation; chain/trust validation; RFC 3161 timestamp; OCSP/CRL; certificate expiry; key isolation; append-only audit; final evidence bundle. Do not mark production-ready based only on successful API responses.

## 7. Mail / Calendar / Meet

Keep the existing Frappe Mail/JMAP, Calendar and Meet code and backend. Add only cross-app workflows: Drive attachments, document links, meeting docs, transcription summaries, action items and AI drafts. Do not copy GenOffice's shell or a separate mail client.

## 8. Pages / Canvas

- Umo (Vue 3 + Tiptap, MIT): native Vue integration for Pages/Notes, quick docs, markdown and rich content.
- BlockSuite/AFFiNE: optional canvas/knowledge/edgeless editor; mount as isolated React-based editor element. Do not reuse AFFiNE's private/backend data layer.
- Both save through a Frappe-owned resource adapter and enforce Frappe permissions.

## 9. Desktop

Start from `CasualOffice/desktop/apps/shell/` and its `src-tauri/` code (Apache-2.0), not a blank Tauri project. Reuse Tauri 2 file open/save dialogs, filesystem scope, window management, update, native commands and platform packaging. Replace the local-only store and standalone launcher UI with authenticated Suite URL/session and Drive API. Keep the same web frontend and editor elements inside the app. Implement secure token storage, file associations and offline revision queue only where missing.

## 10. Mobile

Keep the Suite responsive PWA; add Capacitor 8 native shells. Reuse selected configuration/plugin patterns from AFFiNE `packages/frontend/apps/android`, `ios` and `mobile-shared`, but do not import the AFFiNE app's `@affine/core`/backend. Use a single Suite frontend bundle and Frappe APIs; add camera scanning, native share sheet, local secure storage, push, deep links, keyboard/safe-area handling and offline files. Remove current Sheets mobile blocker only after grid touch/virtualization tests pass; implement focused formula-bar and selection UX on phone.

## 11. AI across all apps

Extract GenOffice's provider, agent, CLI/MCP and document-ops code from Apache-licensed public paths only. Add a single Frappe-controlled AI gateway and tool registry. Every tool receives a user+tenant-scoped Frappe authorization context. AI edits create diffs/revisions; email sending, external sharing, deletion and signing require explicit approval.
