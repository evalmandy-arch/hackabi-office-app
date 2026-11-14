# Unified Office — Frappe Integration Starter

This is a **source-pinned integration overlay and development harness**, not a pre-built copy of upstream products and not a production-ready suite. The production target is a fork/extension of `frappe/suite` itself. Do not deploy this folder as a second application shell: the small `frontend/` in this package is only an isolated adapter prototype.

## What is included

- A small backend integration scaffold for testing API contracts. In the product, move the resulting DocTypes/endpoints into the Frappe Suite app (or keep a backend-only companion app) and register UI routes in `frappe/suite/frontend/src/apps/registry.ts`.
- A Vue 3 + TypeScript adapter prototype. The production frontend must reuse Frappe Suite's existing `SuiteLayout`, router, `FrappeUIProvider` and `frappe-ui` git submodule. Do not ship a parallel shell or `frappe-ui` npm version.
- Umo Editor adapter for rich-content pages/documents. Umo is not treated as a DOCX round-trip engine.
- Univer Sheets adapter for workbook-model editing. The open-source Univer snapshot is **not** an XLSX import/export replacement; connect a separately validated file-format engine.
- BlockSuite integration boundary for canvas/knowledge pages; the upstream is fetched for inspection, not blindly embedded.
- Capacitor 8 mobile wrapper and Tauri 2 desktop wrapper using the same frontend build.
- A minimal companion-app API scaffold and signing-envelope metadata. Existing Suite Writer Document, Sheet, Sheet Snapshot, Drive File and permission models remain authoritative.
- A signing service contract that deliberately refuses to sign until a reviewed OpenSeal/pyHanko-backed implementation is installed and configured.
- Upstream repository manifest and script that clones actual upstream code into `upstreams/` and records commit SHAs.

## Architecture decisions

1. **Frappe Suite remains the platform backbone.** Keep its Mail, Drive, Calendar, Meet and existing permissions/data models. Install this app as an additional Frappe app; do not fork/rebuild Suite unless a reviewed integration requires a small upstream patch.
2. **Frappe UI/Vue owns the product shell.** Editors are modules mounted inside the same navigation, session, theme and document context.
3. **Umo is the rich-content/WYSIWYG candidate**, not a fidelity guarantee for DOCX. For professional DOCX editing, benchmark the current Frappe Writer, Casual Docs and GenOffice/OpenDoc paths and select one canonical serializer.
4. **Univer is the spreadsheet interaction engine candidate.** The OSS snapshot is not XLSX interchange. Use a verified XLSX importer/exporter such as an approved OpenCalc/GenOffice pipeline after compatibility testing.
5. **BlockSuite is an optional canvas/knowledge editor**, not a replacement for the whole AFFiNE application.
6. **PDF/signing is a separate trust boundary.** Never implement cryptography ad hoc or store private signing keys in Frappe DocTypes/browser storage. OpenSeal is a candidate requiring security review; pyHanko is separately pinned as an independent verifier/test oracle.
7. **Desktop and mobile wrap the same Vue app.** Platform-specific features are added with Tauri/Capacitor plugins; they are not separate product UIs.

## Requirements

- A Frappe Bench and a compatible Frappe/Suite release. Pin versions/commits in your environment before production.
- Python version required by the selected Frappe release.
- Node.js >=20.19 and npm.
- Git, Rust toolchain for Tauri, and Android Studio/Xcode as required for mobile builds.
- Docker/Podman is recommended for local auxiliary services.

## 1. Fetch source repositories

The actual upstream repositories are **not bundled** in this ZIP. Exact commit pins were inspected and recorded in `upstreams/upstreams.lock.json`. Run the pinned fetch script in an environment with GitHub/network access:

```bash
./scripts/fetch-upstreams.sh core
./scripts/fetch-upstreams.sh office
./scripts/fetch-upstreams.sh canvas
./scripts/fetch-upstreams.sh signing
./scripts/fetch-upstreams.sh desktop
./scripts/fetch-upstreams.sh ai
```

Or fetch all sources:

```bash
./scripts/fetch-upstreams.sh all
python scripts/inventory-upstreams.py
```

The fetch script checks out the exact commits already recorded in `upstreams/upstreams.lock.json`; it must not silently advance to HEAD. It then initializes the source projects' pinned submodules. The inventory script records package manifests, license files, source file counts and keyword hints. The remote source audit in `docs/REPOSITORY-RECONNAISSANCE.md` identifies the actual candidate file paths. Commit the lock file so all agents work against the same versions.

The `genspark-ai/genoffice` public repository has a separately licensed `ee/` area; do not copy it unless you have the correct rights. AFFiNE also has path-specific licensing exceptions; review the source/license register before copying.

## 2. Integrate with Frappe Suite (production target)

**Do not deploy the prototype `/unified-office` shell as a second product.** The production UI belongs inside the existing `frappe/suite` frontend. The exact native integration points are listed in `docs/FRAPPE-SUITE-ROUTER-INTEGRATION.md`.

Recommended production workflow:

1. Fork `frappe/suite` at the commit in `upstreams/upstreams.lock.json`.
2. Apply the route/registry integration to that fork, retaining its `SuiteLayout`, auth guard, app container, boot/session and Frappe UI submodule.
3. Copy only the required backend DocTypes/API/service glue into Suite's Python app, after checking whether an equivalent already exists.
4. Keep existing `Writer Document`, `Sheet`, `Sheet Snapshot`, Drive `File`, and Drive permission/storage APIs as the source of truth.
5. Build and test the integrated Suite frontend with the Node/Python versions required by that pinned Suite commit.

The companion Frappe app in this ZIP is optional for isolated service-contract development. If you install it into a test Bench, it exposes only a bootstrap endpoint and a deliberately disabled signing endpoint; it is not the production application UI.

## 3. Build the web frontend

```bash
cd frontend
npm install
npm run build:frappe
```

The Vite output is configured for Frappe's `/assets/unified_office/frontend/` path. The Frappe page route is `/unified-office`. The frontend harness uses the same Frappe UI integration helpers for testing. Production UI routes and components should be added to the existing Frappe Suite frontend and use its already-configured `FrappeUIProvider`.

For local frontend development:

```bash
npm run dev
```

Set `VITE_FRAPPE_BASE_URL` in `.env.local` if the Vite dev server talks to a different Frappe origin. Configure CORS only for local development; production should use same-origin hosting.

## 4. Mobile and desktop wrappers

Mobile:

```bash
cd frontend
npm run build:native
npx cap add android
npx cap add ios
npx cap sync
npx cap open android
```

Desktop:

```bash
cd frontend
npm run build:native
npm run tauri dev
# production package:
npm run tauri build
```

The wrappers are scaffolds. Before distributing, implement secure native login/token storage, deep links, file associations, offline cache, background sync, push notifications, platform entitlements and signing/notarization.

## 5. Run checks

```bash
python -m compileall unified_office
python -m json.tool unified_office/unified_office/doctype/office_signing_envelope/office_signing_envelope.json >/dev/null
bash -n scripts/fetch-upstreams.sh
```

Frontend dependencies/build are not pre-installed in this artifact. Run `npm install` and the build in your own environment and commit the lockfile.

## 6. Production blockers (do not skip)

- Inspect and pin exact upstream commits; verify licenses and notices.
- Replace demo editor persistence with the canonical Frappe Drive file/version APIs.
- Build and test DOCX/XLSX/PPTX import/export round trips with a representative Office corpus.
- Configure authentication across browser, Tauri, Capacitor and collaboration WebSockets.
- Implement file permission checks on every API, download URL, WebSocket and AI tool.
- Finish and security-test signing service integration (PAdES, certificate validation, timestamping, revocation, evidence, key protection).
- Implement transactional save, conflict detection, revision recovery and offline sync.
- Run dependency, SAST, DAST, accessibility, performance and tenant-isolation tests.

See `docs/FRAPPE-SUITE-ROUTER-INTEGRATION.md`, the app-by-app extraction map, `docs/` and `AGENTS.md` before implementation.


## Critical architecture correction (2026-11-14)

- Production product repository: a controlled fork of `frappe/suite`, not a second `/unified-office` shell. The current Suite already has a single launcher/registry and lazy routes for Drive, Writer, Sheets, Slides, Meet, Mail and Calendar.
- Add PDF, Sign, Pages/Notes and optional Canvas by extending Suite's existing app registry and route structure. Keep the same shell and account context.
- Do not use this prototype's `OfficeDocument` content store as the product source of truth. Reuse `Writer Document`, `Sheet`, `Sheet Snapshot`, Frappe Drive `File` and existing Drive APIs. Add only metadata required for editor sessions/signing envelopes.
- Casual Docs' Vue wrapper is currently a stub; mount its working React editor as an in-page React island/custom element within the native Vue route. Do not use an iframe unless an isolation test proves it necessary.
- Casual Sheets and Casual Slides use different Univer fork versions (Sheets 0.25.0, Slides 0.24.0). Build isolated editor bundles/custom elements or complete an upgrade/compatibility project before sharing one dependency graph.
- Frappe Suite frontend currently requires Node >=20.19; Suite's Python project declares Python >=3.14,<3.15. This build environment is Python 3.13.5, so a local Bench installation/build cannot be certified here.

## How this repository uses this package

The package is committed here as the **source of truth for the plan and the
upstream pins**, not as the production application:

- `docs/`, `upstreams/`, `scripts/` and `AGENTS.md` are authoritative.
  Work is only done against the SHAs in `upstreams/upstreams.lock.json`.
- The companion app + `/unified-office` shell in this folder is deployed to
  `office.hackabi.com` as an isolated **prototype lab** so the document API,
  permissions and editor adapters can be exercised on a real bench. It is not
  the product and must not be extended with product features.
- Production work happens in `server/suite` (our fork of `frappe/suite`):
  new apps go into `frontend/src/apps/registry.ts` and
  `frontend/src/router/index.ts`, and editors mount inside the existing
  Writer/Sheets/Drive routes. No second shell, no duplicate content store.
