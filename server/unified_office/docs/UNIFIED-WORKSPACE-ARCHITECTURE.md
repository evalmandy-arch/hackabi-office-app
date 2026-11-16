# Unified Workspace — product architecture

Status: **design + first vertical slice**. Nothing here claims WPS-level parity
today. This document defines how the pieces fit, what is reused, and in which
order the slices ship.

## 1. Shape of the product

One application, one account, one shell.

```
Frappe (identity, permissions, storage, workflow)
└── Suite SPA (Vue 3 + frappe-ui)  ← the only product shell
    ├── Mail / Calendar / Meet / Drive        (existing Suite)
    ├── Writer    → Casual Docs DOCX engine   (React island)
    ├── Sheets    → Casual Sheets / Univer    (isolated bundle)
    ├── Slides    → Casual Slides / Univer    (isolated bundle)
    ├── PDF       → viewer + convert/OCR/forms service
    ├── Sign      → OpenSeal + pyHanko verifier (gated)
    ├── Pages     → Umo rich content
    └── AI        → GenOffice-style tools, permissioned by Frappe
```

Rules that keep it coherent:

1. **One shell.** No `/unified-office` product shell, no second login, no
   second file browser. Editors mount inside Suite routes.
2. **One content store.** `Writer Document`, `Sheet`, `Sheet Snapshot`,
   Drive `File` and Drive permissions stay authoritative. Editors are views
   over those records, never a parallel database.
3. **Isolated editor runtimes.** React 19 (Casual Docs) and Univer forks
   (Sheets 0.25, Slides 0.24) are compiled as separate ESM bundles and mounted
   through one host contract. No dependency graph mixing.
4. **One serializer per format.** DOCX = Casual Docs core. XLSX = one chosen
   engine (Casual Sheets first, verified by round-trip corpus). PPTX = one
   chosen engine. Others may import, validate or warn, never silently rewrite.
5. **Frappe is the control plane.** Every file fetch, save, export,
   collaboration token and AI tool call passes Frappe authorization.

## 2. File compatibility strategy

| Format | Read | Write | Engine | Gate |
|---|---|---|---|---|
| DOCX | yes | yes | Casual Docs core (ProseMirror + OOXML parser/serializer) | round-trip corpus, no silent part loss |
| XLSX | yes | yes | Casual Sheets (Univer fork) | formula/format/pivot corpus |
| PPTX | yes | yes | Casual Slides | layout/theme corpus |
| PDF | yes | annotate/convert | PDFium service | render parity |
| ODT/CSV/RTF | import | export | converter service | spot checks |
| Legacy DOC/XLS/PPT | no | no | explicit "convert first" | never pretend |

Unsupported OOXML parts must be preserved or the save must warn/block — the
"silently dropped data" failure mode is the one that loses customer trust.

## 3. WPS Pro feature parity map

Grouped by the capabilities that matter, with the source that provides them.

| Capability | Source | Slice |
|---|---|---|
| Word editing, styles, headers/footers, TOC, track changes, comments | Casual Docs | 1 |
| Template variables + mail merge | Casual Docs `docops` | 2 |
| Spreadsheet formulas, charts, pivot, conditional format | Casual Sheets | 2 |
| Presentations, master layouts, transitions | Casual Slides | 3 |
| PDF view, annotate, convert, OCR, forms | PDFium + GenOffice pipelines | 3 |
| Electronic + certificate signing, envelopes, audit evidence | OpenSeal + pyHanko | 4 (gated) |
| AI writing, summarise, translate, formula help, doc Q&A | GenOffice patterns, Frappe-permissioned tools | 4 |
| Cloud sync, version history, restore | Drive + Frappe versions | 1 |
| Offline open/edit/queue-save | IndexedDB cache + Drive sync queue | 5 |
| Desktop app (Tauri 2) with native dialogs | Casual Desktop patterns | 5 |
| Mobile app (Capacitor 8) | AFFiNE platform patterns, Suite PWA first | 5 |
| Real-time collaboration | Suite Hocuspocus v4 (protocol tests mandatory) | 5 |

WPS-specific extras that are **not** in scope until the core is solid:
PDF-to-Word layout cloning, OCR handwriting, proprietary cloud drive mirroring.

## 4. Slice plan

**Slice 1 — Writer (in progress).**
Casual Docs React 19 island compiled as its own bundle, mounted at
`/writer/casual/:file` inside Suite's Writer app, opening and saving a Drive
DOCX file, with Frappe permission checks on both directions.

**Slice 2 — Sheets + template/docops features.**
Casual Sheets bundle, same host contract, XLSX file round-trip on Drive.
Template variables and mail merge from Casual Docs `docops`.

**Slice 3 — Slides + PDF.**
Casual Slides bundle; PDF viewer/convert/OCR service behind a Frappe app.

**Slice 4 — Sign + AI.**
OpenSeal service contract, pyHanko independent verification, signing disabled
until key isolation and PAdES validation pass. AI tools reuse the same
permission layer and require explicit confirmation for send/share/delete/sign.

**Slice 5 — Offline, desktop, mobile, collaboration.**
Offline queue, Tauri shell, Capacitor shell, Hocuspocus compatibility work.

## 5. Bundling and deployment

- Editor bundles live in `server/unified_office/editors/<id>/`, each with its
  own `package.json` and Vite config, built from the pinned upstream sources.
- Bundles are emitted to `server/suite/public/unified/<id>/` and served by the
  existing `officestatic` cache router (1 week, immutable assets).
- Suite loads a bundle lazily with `loadIsolatedBundle()` and mounts it through
  the `EditorHost` contract in `frontend/src/bridges/`.
- Bun (≥1.3.14) builds the Casual editor packages; Node/npm builds the small
  host bundles. Both run in the `frontend` CI job.

## 6. What "unified" means in practice

A user opens one URL. Drive shows files with real Office previews and opens
them in the right editor. The same document opens in the desktop and mobile
apps. There is one identity, one permission model, one search, one activity
feed, one place where versions and sharing live. Editors are engines inside
that product, not destinations with their own navigation.
