# Unified Office — Frappe Integration Starter

This is a **development integration scaffold**, not a pre-built copy of the upstream products and not a production-ready office suite. It gives the team a Frappe app, a Frappe UI/Vue shell, editor adapters, desktop/mobile wrappers, a source-fetch workflow and strict agent instructions.

## What is included

- A custom Frappe app (`unified_office`) designed to install beside `frappe/suite` on the same Bench/site.
- A Vue 3 + TypeScript frontend using the documented Frappe UI Vite plugin, Tailwind preset, stylesheet and FrappeUIProvider.
- Umo Editor adapter for rich-content pages/documents. Umo is not treated as a DOCX round-trip engine.
- Univer Sheets adapter for workbook-model editing. The open-source Univer snapshot is **not** an XLSX import/export replacement; connect a separately validated file-format engine.
- BlockSuite integration boundary for canvas/knowledge pages; the upstream is fetched for inspection, not blindly embedded.
- Capacitor 8 mobile wrapper and Tauri 2 desktop wrapper using the same frontend build.
- Frappe DocTypes/API for workspace-native editor documents and signing-envelope metadata.
- A signing service contract that deliberately refuses to sign until a reviewed OpenSeal/pyHanko-backed implementation is installed and configured.
- Upstream repository manifest and script that clones actual upstream code into `upstreams/` and records commit SHAs.

## Architecture decisions

1. **Frappe Suite remains the platform backbone.** Keep its Mail, Drive, Calendar, Meet and existing permissions/data models. Install this app as an additional Frappe app; do not fork/rebuild Suite unless a reviewed integration requires a small upstream patch.
2. **Frappe UI/Vue owns the product shell.** Editors are modules mounted inside the same navigation, session, theme and document context.
3. **Umo is the rich-content/WYSIWYG candidate**, not a fidelity guarantee for DOCX. For professional DOCX editing, benchmark the current Frappe Writer, Casual Docs and GenOffice/OpenDoc paths and select one canonical serializer.
4. **Univer is the spreadsheet interaction engine candidate.** The OSS snapshot is not XLSX interchange. Use a verified XLSX importer/exporter such as an approved OpenCalc/GenOffice pipeline after compatibility testing.
5. **BlockSuite is an optional canvas/knowledge editor**, not a replacement for the whole AFFiNE application.
6. **PDF/signing is a separate trust boundary.** Never implement cryptography ad hoc or store private signing keys in Frappe DocTypes/browser storage. OpenSeal is a candidate requiring security review; pyHanko can be used as an independent verifier.
7. **Desktop and mobile wrap the same Vue app.** Platform-specific features are added with Tauri/Capacitor plugins; they are not separate product UIs.

## Requirements

- A Frappe Bench and a compatible Frappe/Suite release. Pin versions/commits in your environment before production.
- Python version required by the selected Frappe release.
- Node.js >=20.19 and npm.
- Git, Rust toolchain for Tauri, and Android Studio/Xcode as required for mobile builds.
- Docker/Podman is recommended for local auxiliary services.

## 1. Fetch source repositories

The actual upstream repositories are **not bundled** in this ZIP. Run this script in an environment with GitHub/network access:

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

The fetch script checks out the advertised default-branch commit and writes `upstreams/upstreams.lock.json`. The inventory script records package manifests, license files, source file counts and keyword hints. Review the exact source files and tests before extracting code; keyword hits are discovery hints, not proof a feature is complete. Commit the lock file so all agents work against the same versions.

The `genspark-ai/genoffice` public repository has a separately licensed `ee/` area; do not copy it unless you have the correct rights. AFFiNE also has path-specific licensing exceptions; review the source/license register before copying.

## 2. Install the Frappe app

From your Bench directory, clone/copy this repository into `apps/unified_office`, then:

```bash
bench --site your-site.local install-app unified_office
```

Then build the frontend and Frappe assets:

```bash
cd apps/unified_office/frontend
npm install
npm run build:frappe
cd ../..
bench build --app unified_office
bench --site your-site.local migrate
```

If the repository is elsewhere, use Bench's normal app installation workflow and ensure the Python package is importable. Install `frappe/suite` separately following its pinned upstream instructions. The custom app does not replace Suite.

## 3. Build the web frontend

```bash
cd frontend
npm install
npm run build:frappe
```

The Vite output is configured for Frappe's `/assets/unified_office/frontend/` path. The Frappe page route is `/unified-office`. The frontend uses the current Frappe UI setup: `frappe-ui/vite`, `frappe-ui/tailwind`, `frappe-ui/style.css` and `FrappeUIProvider`.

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
python -m json.tool unified_office/unified_office/doctype/office_document/office_document.json >/dev/null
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

See `docs/` and `AGENTS.md` before implementation.
