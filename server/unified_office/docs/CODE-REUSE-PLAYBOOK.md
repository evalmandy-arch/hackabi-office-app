# Code reuse playbook — what to extract and how to combine it

This is a source-inspection guide. Exact file paths and APIs must be generated from the pinned upstream checkout by `scripts/inventory-upstreams.py`; do not guess paths or copy by repository name alone.

## Web platform and Frappe compatibility
- Use `frappe/suite` as the installed product platform and keep its existing app modules where they already work.
- Use `frappe-ui` package entry points for components, Frappe composables, Tailwind preset, stylesheet and Vite plugin. Keep forms, dialogs, tables, dropdowns, drawers, buttons, notifications and app-shell primitives on the shared library.
- Use the Frappe UI provider at the root and Frappe's own API/permission system for server-side operations.
- Do not transplant a second app shell from AFFiNE or GenOffice.

## Writer and rich content
- Use Umo's published Vue package and its documented `UmoEditor` component. Extract editor configuration, extension composition, method callbacks and CSS tokens only where needed.
- Umo is a Vue 3 + Tiptap 3 editor. Use it first for rich-content workspace pages and as a Writer UI candidate.
- For Office DOCX fidelity, separately inspect Casual Docs and OpenDoc engines plus GenOffice's package-preserving processor. Build one adapter that owns import, save and export; use Umo content only if round-trip tests prove the required fidelity.
- Map author identity, comments, review, autosave and revisions to Frappe users/Drive; replace Umo demo storage callbacks.

## Sheets
- Use Univer OSS presets/packages as the spreadsheet UI/content model candidate. Start with `@univerjs/presets` + `@univerjs/preset-sheets-core` and use public Facade APIs, commands and snapshots.
- Inspect formulas, calculation, formatting, conditional formatting, validation, filters, pivot, charts, undo/redo, import/export and collaboration implementations.
- Compare with Frappe Sheets and Casual Sheets before deciding the canonical editor.
- Univer JSON workbook snapshots are not XLSX. Univer's docs distinguish snapshots from separately distributed Office file-conversion capabilities. Evaluate OpenCalc/GenOffice or a licensed converter for actual XLSX interchange.

## Slides
- Retain existing Frappe Slides until Casual Slides is built and tested at a pinned commit.
- Inspect Casual Slides for ribbon, slide pane, canvas, notes, themes, layouts, animations, transitions and PPTX serializers.
- Use GenOffice presentation operations for batch/AI editing where they do not conflict with the chosen serializer.
- Do not promise collaborative Slides until the selected model passes concurrency and revision tests.

## Canvas and knowledge pages
- Use BlockSuite packages selectively for block editors, canvas and collaboration primitives.
- AFFiNE is a product/UX reference; do not transplant its entire React/Electron app or backend into Frappe.
- Inspect per-path licenses and keep MPL-2.0 obligations for BlockSuite files.

## PDF and signing
- Use GenOffice/PDFium implementation candidates for actual text/image stream editing, and PDF.js for viewing/rendering where appropriate.
- Inspect OpenSeal's Rust crates for fields, form handling, PAdES, timestamps, signature validation and hash-chained evidence. It is pre-alpha: run tests, threat review and reproducible signature validation before production use.
- Use pyHanko for independent verification, subject to its licensing/commercial terms.
- Frappe should own envelopes, roles, consent, workflow state, notifications and Drive references; an isolated signing service should own cryptographic operations and key access.
- Require HSM/KMS or OS/hardware key integration for production private keys; never store keys in ordinary DocTypes or browser storage.

## Desktop
- Use one Tauri 2 shell around the same Vue frontend. Inspect Casual Desktop and GenOffice for reusable Rust file access, offline editing, sync queue and file association code.
- Integrate platform APIs through narrow Tauri commands/plugins with least-privilege filesystem scopes.
- Do not embed the full GenOffice Electron desktop UI as a second product.

## Mobile
- Use Capacitor 8 with the same responsive Vue frontend, native app IDs and platform targets.
- Reuse official Capacitor plugins for camera scanning, filesystem, share sheet, network state, push and preferences.
- Inspect Umo Mobile package/licensing before considering it: docs describe a separate touch-first editor product, not desktop Umo with a CSS switch. The starter uses a shared responsive shell until access and license are confirmed.
- Build native auth bridge, secure token storage, URL scheme/deep links, background sync and offline conflict handling before production.

## AI and agents
- Reuse GenOffice public AI operations, CLI/MCP definitions and local processing where they can run in a service or worker without bringing its entire Electron app.
- Exclude GenOffice's separately licensed `ee/` directory unless licensed.
- Route all AI actions through Frappe authorization, user context, tenant boundaries and explicit confirmation for external or irreversible actions.
