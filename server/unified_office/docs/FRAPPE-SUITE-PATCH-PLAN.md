# Frappe Suite-native patch plan

Apply these changes to a branch of the pinned `frappe/suite` repository after source fetch.

## Patch P0 — no second shell

- Do not copy the standalone `frontend/src/app/App.vue`, router or sidebar into production.
- Keep `frontend/src/App.vue`, `SuiteLayout.vue`, `frontend/src/router/index.ts` and `frontend/src/apps/registry.ts`.
- Add new app folders/routes to the existing app architecture.
- Update registry tests (`frontend/src/apps/registry.test.ts`) and router static route tests.

## Patch P1 — resource contracts

- Remove the starter `OfficeDocument` content DocType from the production path.
- Use `Writer Document` and Writer versioning for Suite-native documents.
- Use `Sheet` and `Sheet Snapshot` for Suite spreadsheet resources.
- Use Drive `File` plus `content_doctype/content_docname` for uploaded and externally edited Office files.
- Add `Office Editor Session` only for expiring session metadata if needed; it must not store file bytes/content JSON.
- Add `Signing Envelope`, `Signing Recipient`, `Signing Event`, `Signing Template` only after mapping to OpenSeal service model.

## Patch P2 — apps and route registry

Add/extend app route folders under `frontend/src/apps/`:
- `writer`: Casual Docs DOCX editor element plus existing Writer native-content mode.
- `sheets`: Casual Sheets full editor element with Suite Sheet/Drive adapter.
- `slides`: Casual Slides editor element with Suite presentation adapter.
- `pdf`: PDF Studio.
- `sign`: signing envelope and verification workspace.
- optional `pages` (Umo) and `canvas` (BlockSuite).

Register app icons/route prefixes in `frontend/src/apps/registry.ts`. Mark PWA eligibility only after phone layouts are usable; do not set every app pwa=true before mobile QA.

## Patch P3 — build graph

- Frappe Suite uses its own Yarn workspace and `frappe-ui` git submodule. Do not replace package versions blindly.
- Build Casual Docs from its nested Bun workspace and package the React editor bundle.
- Build Casual Sheets from its pinned pnpm workspace (including pinned submodules).
- Build Casual Slides from its pinned pnpm workspace (including its separate Univer fork).
- Publish editor bundles as same-origin static assets/custom elements consumed by lazy Suite routes.
- Keep per-editor dependency graph isolated until React/Univer versions are aligned and tested.

## Patch P4 — mobile/desktop

- Desktop: port only `apps/shell/src-tauri` native commands/plugins from Casual Desktop into a branded Tauri app loading Suite routes.
- Mobile: package Suite frontend using Capacitor 8; adapt native plugin/config patterns from AFFiNE while excluding AFFiNE app/core/backend.
- All clients use one resource identity and the same Frappe APIs/revision logic.

## Patch P5 — release gates

- Writer DOCX corpus, Sheets XLSX/XLSM corpus, Slides PPTX corpus, PDF/signature corpus.
- Multi-client collaboration and permission revocation tests.
- Cross-platform native login, file opening, share, push, secure storage and offline conflict tests.
- License notices and provenance report checked into the product repository.
