# Repository reconnaissance and exact source map — 2026-11-14

This report is based on public GitHub repository metadata, commit endpoints, contents/tree endpoints, package manifests, README/architecture docs, and submodule gitlinks inspected on 2026-11-14. Exact commit SHAs are in `../upstreams/upstreams.lock.json`.

**Important execution limitation:** the GitHub connector was able to inspect source remotely, but the local build container could not resolve `github.com` (`git ls-remote` failed with DNS resolution). Therefore no upstream tree is claimed to have been cloned, compiled, or tested in this environment. Run `scripts/fetch-upstreams.sh all` in a network-enabled development environment.

## 1. Canonical platform: `frappe/suite`

Repository: https://github.com/frappe/suite/tree/2a50bee8b8e59068ebb6408e25d45a75e727ec5b

Verified structure:

- `frontend/src/App.vue` mounts `SuiteLayout` and `router-view`.
- `frontend/src/shell/SuiteLayout.vue` is the native shared application shell.
- `frontend/src/apps/registry.ts` is the single app registry/launcher list. It currently contains Drive, Slides, Writer, Sheets, Meet, Mail and Calendar.
- Each app has its own lazy route module: `frontend/src/apps/<app>/routes.ts`.
- Existing editor code lives in `frontend/src/apps/writer/`, `frontend/src/apps/sheets/`, and `frontend/src/apps/slides/`.
- Existing shared design components/utilities live in `frontend/src/components/`, `frontend/src/composables/`, `frontend/src/shell/` and the `frappe-ui` submodule.
- Backend applications live in `suite/drive`, `suite/writer`, `suite/sheets`, `suite/slides`, `suite/mail`, `suite/calendar`, `suite/meet`, with shared services under `suite/suite_core`.
- `frontend/package.json` pins `frappe-ui` to git commit `4fede41aec287fe629d8d3d2041d06b9dbce1046`; use the Suite submodule instead of a separately chosen npm version.
- `frontend/package.json` currently uses `@hocuspocus/provider` `^4.1.0`; the Casual Office editor projects use Hocuspocus 2.x. Their collaboration clients are not drop-in compatible without a protocol/provider migration test.
- `pyproject.toml` currently requires Python `>=3.14,<3.15` and declares Frappe `>=16,<18`; `frontend/package.json` requires Node `>=20.19`.

### Existing data models that must be reused

- Writer: `suite/writer/doctype/writer_document/writer_document.json` includes `content`, `settings`, `versions`, `updates`, `ycomments`, `html`, and `collab`.
- Sheets: `suite/sheets/doctype/sheet/sheet.json` includes `sheets_data`, op-log head sequence and snapshot link.
- Sheet history: `suite/sheets/doctype/sheet_snapshot/sheet_snapshot.json` persists snapshots and sequence numbers.
- Drive APIs: `suite/drive/api/files.py`, `suite/drive/api/storage.py`, `suite/drive/api/permissions.py`, `suite/drive/api/list.py`, and `suite/drive/utils/`.
- Drive links content through existing File metadata such as `content_doctype` and `content_docname`; do not create a parallel `OfficeDocument` binary store.

### Product integration points

1. Extend `frontend/src/apps/registry.ts` and add lazy routes under `frontend/src/apps/<new-id>/routes.ts` for Sign, PDF and optional Pages/Canvas.
2. Replace/augment the inner editor components in existing Writer/Sheets/Slides routes; preserve `SuiteLayout`, auth guards, navigation, settings and File/Drive model.
3. Extend existing Frappe DocTypes/APIs only where the source audit proves missing capabilities.
4. Do not deploy the starter's `/unified-office` shell as the real product.

## 2. DOCX: Casual Office Docs

Repository: https://github.com/CasualOffice/docs/tree/77e9530dc8ae9629399569fae4638214c39f48d3

The outer repository is Apache-2.0. The nested `docx-editor/` code has its own MIT `LICENSE` (EigenPal attribution must be retained).

Useful source paths:

- `docx-editor/packages/core/src/docx/` — DOCX import/serialization.
- `docx-editor/packages/core/src/layout-engine/` and `layout-painter/` — page layout and painting.
- `docx-editor/packages/core/src/prosemirror/` — editing schema/extensions.
- `docx-editor/packages/react/src/components/DocxEditor.tsx` — working editor component.
- `docx-editor/packages/react/src/components/CasualEditor.tsx` — higher-level host wrapper with FileSource/autosave/collaboration options.
- `docx-editor/packages/react/src/components/features.ts` — feature flags/feature identifiers.
- `docx-editor/packages/react/src/signing/` — in-editor signature appearance/field UX; not a substitute for cryptographic PAdES signing.
- `docx-editor/packages/react/src/file-source/` and `version-history/` — host abstractions to adapt to Frappe.

**Critical verified detail:** `docx-editor/packages/vue/src/renderAsync.ts` is a placeholder and throws `renderAsync is not yet implemented`. Do not use the Vue wrapper as if it were working. Mount the actual React editor in a Vue route through a tested React root/custom-element bridge. Keep the Suite shell and Drive state in Vue/Frappe.

The Casual Docs repo pins a `collab` submodule at `9b2a9a2d4928358efa0d298d14a601915df6a724`; do not automatically use it as the Suite collaboration service.

## 3. XLSX: Casual Sheets + Univer

Repository: https://github.com/CasualOffice/sheets/tree/87a63902d94c85b3c50d3210055373a3d3bae991

Useful source paths:

- `apps/web/src/UniverSheet.tsx` — full editor composition.
- `apps/web/src/shell/` — Office-style shell, ribbon, formula bar, status bar, file/share panels.
- `apps/web/src/univer-facade.ts` — typed facade that reduces direct Univer internals.
- `apps/web/src/collab/` — Univer/Yjs bridge, presence and replay logic.
- `apps/web/src/file-source/` — browser/WOPI/personal file source abstraction.
- `apps/web/src/xlsx/` — XLSX import/export pipeline.
- `apps/web/src/pivots/`, `charts/`, `sparklines/`, `touch/`, `recovery/`, `version-history/` — useful feature areas.
- `packages/sdk/src/index.ts` exports signing/embed/sheets, but its own `docs/SDK_ARCHITECTURE.md` states that the published SDK does not expose the full editor; the complete editor lives in `apps/web/src/UniverSheet.tsx` and `apps/web/src/shell/`.

**Version/pinning warning:** Casual Sheets uses Univer `0.25.0` packages and pins `vendor/univer-revamp` to commit `3b7897290acbd402bde848b4b1bd90eb7a8a8953`. Do not pair it with `dream-num/univer` 1.4.0 packages from the separate current repo branch.

Casual Sheets also pins `vendor/design-system` (commit `b75531b8...`) and `apps/server` collaboration code (commit `32aa4077...`).

## 4. PPTX: Casual Slides + OpenPresent

Repository: https://github.com/CasualOffice/slides/tree/2762698ebbc2e2986ef2103798bdd21187182de2

Useful source paths:

- `apps/web/src/UniverSlide.tsx` — slide editor composition.
- `apps/web/src/shell/` — ribbon, slide panel, presenter and property panels.
- `apps/web/src/pptx/` — PPTX parsing/export worker pipeline.
- `apps/web/src/collab/` — experimental collaboration.

The Slides app uses Univer `0.24.0` and React `18.3.1`; it pins `univer-revamp` to `379769f723510452ee27efd624e40a3f68923a54`. Collaboration is gated/experimental in its README. Its version is different from Casual Sheets' 0.25.0.

**Runtime isolation decision:** initially build Sheets and Slides as separately bundled editor elements (or align their forks only after regression testing). Do not let both different Univer package graphs resolve into one shared dependency instance.

OpenPresent (`CasualOffice/openpresent`, Apache-2.0, pre-alpha) is a candidate headless PPTX import/export/preservation engine. Its README documents a schema/fidelity checklist and explicitly marks several edit features as incomplete. Use it as a compatibility lab/engine candidate, not a replacement for the working Slides editor yet.

## 5. DOCX/XLSX/PPTX specialist engines

- OpenDoc (`CasualOffice/opendoc`, Apache-2.0, pre-release): Rust workspace with model/import/export/OOXML/layout/render/SDK/WASM crates. Candidate loss-aware document engine.
- OpenCalc (`CasualOffice/opencalc`, Apache-2.0, alpha): Rust workspace with model/formula/OOXML/import/export/eval/render/SDK/WASM crates; embeds as `<opencalc-sheet>`. Candidate XLSX/XLSM/ODS engine; test against Casual Sheets and Office corpus before selecting canonical write path.
- GenOffice (`genspark-ai/genoffice`, Apache-2.0 public root): contains app modules for Docs, Sheets, Slides, PDF and Shell, plus document engines, conversion pipelines, AI providers, agent core, CLI and MCP. Exclude `ee/` unless separately licensed.
- Keep exactly one canonical serializer/writer per Office format in production. Other engines can be independent validators/importers/renderers until lossless equivalence is proven.

## 6. PDF and signatures

OpenSeal (`CasualOffice/openseal`, Apache-2.0, pre-alpha) has Rust crates for model, PDF, crypto, fields, PII, verification, flattening, sealing, audit, certificates, SDK, WASM and workflow; the repository includes isolated key-service and worker/server crates. It is the strongest extracted signing workflow candidate found.

Integrate OpenSeal behind an isolated signing service and Frappe-native Sign UI. The Frappe layer should own envelopes, signers, routing policy, Drive references and audit display. The signing service should own cryptographic sealing and key operations. Require independent validation, key isolation (HSM/KMS/PKCS#11 or equivalent), timestamp and revocation validation, append-only evidence, and penetration testing before enabling production signatures.

Casual Docs' `react/src/signing/` is UI-level signature appearance/field UX. It does not replace OpenSeal's cryptographic PDF signature engine.

## 7. Web, desktop and mobile source choice

- Web: Frappe Suite's existing Vue 3 + Frappe UI frontend. Extend its shell/routes; do not build a second shell.
- Desktop: Casual Desktop (`CasualOffice/desktop`, Apache-2.0) is already a Tauri 2 shell with OS file dialogs, per-document windows and update integration. Reuse native Tauri commands/plugins; replace its local-only data flow with authenticated Frappe Drive APIs and add offline conflict-safe sync. Do not reuse its standalone UI shell as the product shell.
- Mobile: AFFiNE has Capacitor 8 apps in `packages/frontend/apps/android`, `ios`, `mobile` and `mobile-shared`. Its native wrapper/config patterns are useful, but the app imports AFFiNE's own `@affine/core`, infrastructure and BlockSuite. Extract platform plugin/config patterns only; compile the Frappe Suite Vue application into the Capacitor app and connect it to Frappe. A responsive Suite PWA remains the first mobile experience.
- AFFiNE root license is path-sensitive: root states MIT for content outside `packages/backend` and `packages/common/native`; backend server files have a separate EE license. Do not copy those excluded paths.
- BlockSuite is for Edgeless/canvas/knowledge pages, not Writer replacement. Its separate public repo is MPL-2.0; preserve notices/source disclosure obligations for modified covered files.

## 8. Known incompatibilities and blockers

1. Frappe Suite Hocuspocus provider v4.x vs Casual Docs/Sheets collab projects v2.x.
2. Casual Sheets Univer v0.25 fork vs Casual Slides Univer v0.24 fork.
3. Casual Docs Vue adapter is not implemented; React bridge required.
4. Casual Sheets published SDK does not currently export the full editor; reuse `apps/web` source and add a controlled host interface.
5. OpenDoc/OpenCalc/OpenPresent/OpenSeal are pre-release/alpha; do not promote without security, compatibility and load testing.
6. Current source lock is verified remotely, not locally cloned. The container cannot resolve GitHub DNS.
7. Frappe Suite requires Python 3.14; the current container has Python 3.13.5. Node 22.16.0 satisfies the Suite's declared Node >=20.19 requirement.

## 9. Local pin verification (this repository, 2026-11-14)

The blocked items 6 and 7 above were environment limits of the authoring
container. They do not apply here: the deploy host reaches GitHub and runs the
pinned Frappe release.

Verified on the bench host:

| Check | Result |
|---|---|
| `git ls-remote` for frappe/suite, CasualOffice/docs, dream-num/univer | reachable |
| `casual-docs` checked out at `77e9530d` | match |
| `casual-core` checked out at `8a72f1b2` | match |
| Casual Docs tree | 158 MB, `docx-editor/` monorepo (`packages/core`, `packages/react`, `packages/vue`) |
| Casual Core tree | 27 MB, Rust crates + `js/` bindings |
| Bench Python for Frappe 16.53.0 | 3.14 (satisfies Suite's `>=3.14,<3.15`) |

Consequences for the build plan:

- Casual Docs is a real ProseMirror editor with its own DOCX parser,
  serializer and paginated layout engine, and it is a **React 19** package.
  The first milestone is therefore a lazy, isolated React island mounted inside
  Suite's existing Writer route, sharing Frappe session and Drive file APIs.
- Its monorepo builds with **Bun >= 1.3.14** (`bun run build` -> tsup for
  `packages/core` and `packages/react`). Our CI image has Node/npm but not
  Bun, so the integration build needs Bun added to the frontend job (or a
  committed prebuilt package).
- `casual-core` is a Rust crate set, so any feature that needs it requires a
  Rust/wasm toolchain in the image. Nothing in the first milestone should
  depend on that until the JS core is proven.
