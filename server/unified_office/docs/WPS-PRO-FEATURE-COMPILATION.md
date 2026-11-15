# WPS Pro feature compilation — app by app, source by source

> **Engine pivot (2026-11-15):** the owned editors are OpenDoc/OpenCalc/OpenPresent (CasualOffice Rust/WASM), not Casual Docs/Sheets/Slides — decided in `docs/ENGINE-DECISION.md` after a feasibility comparison that included GenOffice. `docs/OPENDOC-PIVOT.md` tracks the migration of this plan. All Suite-side storage, auth and routing are unchanged; "Casual" references below name the earlier candidates and are historical.

Status: **plan of record for the product build.** Every row answers one question:
*where does this capability come from, and what do we do with it?*

Actions:

| Action | Meaning |
|---|---|
| **REUSE** | Already in this repo (Suite fork / Frappe). No new code. |
| **EXTRACT** | Take the upstream module as-is (pinned commit), build it into its own bundle, mount through the editor host. |
| **ADAPT** | Extract, then change the boundary: storage, auth, theme, or protocol. |
| **BUILD** | Nothing upstream does it; it is ours to write. |
| **VERIFY** | Source exists but its fidelity is unproven; must pass a corpus before it ships. |

Sources are pinned in `upstreams/upstreams.lock.json`; paths below refer to a
checkout made by `scripts/fetch-upstreams.sh`. Nothing is claimed as working
unless it is marked **LIVE** in §0.

---

## 0. What is actually built today

| Piece | State |
|---|---|
| Suite shell (12 apps, router, registry) | **LIVE** on office.hackabi.com |
| DOCX editor engine (OpenDoc, pinned + host-I/O patch) | **BUILD IN FLIGHT** — wasm build from `5ac261c`; see `docs/OPENDOC-PIVOT.md` |
| DOCX save path (`document_info`, `save_docx`) | **PROVEN** — 21/21 checks on three real DOCX files (`scripts/verify-unified-api.py`); round trip proven in browser for Casual Docs; OpenDoc re-verification pending build |
| XLSX / PPTX / PDF / Pages / Sign / AI bundles | **ABSENT** |
| Mobile | Android WebView shell + APK CI; not pointed at office; per-app mobile flows untested |
| Desktop | **ABSENT** (no Tauri wrapper in repo) |
| Editor bundle CI | **ADDED** — `.github/workflows/editors.yml` builds from the pin and publishes `editor-bundles` |

The first hard rule of this document: **no bundle is built by hand again.** Every
editor bundle gets a CI job, so a shipped hash maps to a commit.

### 0.1 Performance corrections already landed

| Finding | Before | After |
|---|---|---|
| Casual Docs inlined its 20 font faces as base64 in CSS | 3,422,151 B on every document open | **38,743 B**, fonts fetched once and cached (20 files) |

That is a 3.38 MB saving on the first thing a user does in Writer — open a file.
It was found by measuring the deployed asset, not by reading the library's README.

---

## 1. Writer (DOCX) — Casual Docs

Engine: `CasualOffice/docs` → `docx-editor/` (MIT), React 19 + ProseMirror, OOXML
parse/serialize in `@eigenpal/docx-core`. Milestone 1 = **WPS Writer parity on
DOCX**, not on `.doc`.

| WPS Pro capability | WPS behaviour | Source | Action |
|---|---|---|---|
| Open/save .docx | round-trip without loss | `docx-editor/packages/react` `DocxEditor`, `docx-core` | **LIVE** |
| Styles gallery (Normal, Heading 1–9, Title) | style picker, apply, modify | `docx-core` styles + react toolbar | EXTRACT |
| Character formatting | bold/italic/underline/strike, super/sub, caps, highlight, colour, font, size | react toolbar | EXTRACT |
| Paragraph formatting | align, indent, spacing before/after, line spacing, keep-with-next, page-break-before | react toolbar | EXTRACT |
| Lists | multi-level bullets/numbering, restart, continue | ProseMirror list extensions | EXTRACT |
| Tables | insert, merge/split, borders, shading, width, header row repeat | docx-core table model | EXTRACT |
| Images | inline/floating, wrap modes, crop, alt text | docx-core drawing model | EXTRACT + VERIFY |
| Headers/footers | first/odd/even, page numbers, fields | docx-core sections | **VERIFY** (high-risk part) |
| Page setup | size, margins, orientation, columns, section breaks | docx-core sections | VERIFY |
| TOC | generate, update, page numbers | docx-core fields | **BUILD** (field evaluation) |
| Track changes | accept/reject, by-author colouring | docx-core revisions | **BUILD** (if core lacks it) |
| Comments | anchored threads, resolve | docx-core comments | **BUILD** (if core lacks it) |
| Find/replace | including regex, whole-word | ProseMirror search | BUILD (small) |
| Spelling | dictionary + suggestions | — | BUILD (or vendor a spellchecker) |
| Word count / readability | live counts | — | BUILD (small) |
| Mail merge | CSV/Drive data source, conditional fields | Casual Docs `docops` | EXTRACT (slice 2) |
| Template variables | `{{name}}` binding from Drive/CRM | `docops` | EXTRACT (slice 2) |
| Export PDF | faithful layout | see §5 PDF | ADAPT |
| Print | browser print CSS for the page model | — | BUILD |
| Autosave + versions | every save is a Drive version | `suite/drive/api/office._save` | **REUSE** |
| Conflict detection | second writer cannot silently overwrite | `save_docx` hash check | **LIVE** (code written) |
| Co-editing | realtime, presence | Casual collab (Hocuspocus v2) | **VERIFY** (protocol ≠ Suite v4) |

**Gaps only we can close:** TOC field evaluation, track changes/comments if the
core engine lacks them, print layout for `@page` CSS, spelling.

**Definition of done for Writer:** a 25-file DOCX corpus (tables, nested lists,
headers, TOC, images, comments, tracked changes, RTL) opens, edits, saves and
reopens with byte-level part diff showing no unexplained loss.

---

## 2. Sheets (XLSX) — Casual Sheets, verified by OpenCalc

Engine: `CasualOffice/sheets` (Apache-2.0) — a full app over a **Univer 0.25
fork**. The published SDK is incomplete; integrate `apps/web` source.
Fidelity oracle: `CasualOffice/opencalc` (Rust/WASM, alpha).

| WPS Pro capability | Source | Action |
|---|---|---|
| Grid, selection, freeze panes, zoom | Casual Sheets `apps/web` | EXTRACT |
| Cell formatting | fonts, fills, borders, number formats, alignment, wrap | Univer fork presets | EXTRACT |
| Conditional formatting | rules, colour scales, icon sets, data bars | Univer fork | EXTRACT |
| Formulas | full function library, autocomplete, error display, R1C1 toggle | Univer formula engine | EXTRACT |
| Recalculation | dependency graph, volatile functions | Univer | EXTRACT |
| Charts | insert/edit 20+ types, axis, legend, trendline, combo | Univer charts | EXTRACT + VERIFY |
| Pivot tables | create, refresh, drill-down | Univer pivot (if present) | EXTRACT or **BUILD** |
| Data tools | sort, filter, remove duplicates, text-to-columns, validation, drop-downs | Univer + build | EXTRACT + BUILD |
| Named ranges, hyperlinks, comments | — | Univer | EXTRACT |
| Sheet management | add/rename/colour/hide, group, move | Univer | EXTRACT |
| Print & page setup | print area, fit-to-width, headers, gridlines | — | BUILD |
| XLSX import/export | formulas, styles, charts, defined names, pivot caches | `opencalc` / GenOffice xlsx-gateway | **VERIFY** → one canonical serializer |
| Large sheet performance | 100k rows scroll | Univer | VERIFY |
| Co-editing | cell-level merge | Casual collab (v2) | VERIFY |

**Risk:** Univer fork versions differ between Sheets (0.25) and Slides (0.24).
Two bundles, two runtimes — never one dependency graph.

---

## 3. Slides (PPTX) — Casual Slides, preserved by OpenPresent

Engine: `CasualOffice/slides` (0.1, single-user works) over Univer 0.24 fork.
Preservation oracle: `CasualOffice/openpresent` (pre-alpha Rust/WASM).

| WPS Pro capability | Source | Action |
|---|---|---|
| Slide canvas, thumbnails, reorder | Casual Slides `apps/web` | EXTRACT |
| Masters/layouts | pptx layout model | EXTRACT |
| Text boxes, shapes, lines, connectors | Univer slides | EXTRACT |
| Images, cropping, transparency | Univer slides | EXTRACT |
| Tables on slides | Univer slides | EXTRACT |
| Charts on slides | Univer charts | EXTRACT + VERIFY |
| Transitions | 20+ types, timings | BUILD (Univer lacks) |
| Animations | entrance/emphasis/exit, paths | **BUILD** (largest gap in the source set) |
| Presenter mode | notes, next-slide, timer, audience window | BUILD |
| PPTX import/export | theme, masters, notes, media, embedded fonts | OpenPresent + GenOffice | VERIFY |
| Speaker notes | pane + notes view | EXTRACT |
| Export to video/PDF | — | BUILD (PDF first) |

Slides is the thinnest source. It ships **after** Writer and Sheets, with
animations explicitly flagged as new work.

---

## 4. PDF — GenOffice pipeline + PDFium

| WPS Pro capability | Source | Action |
|---|---|---|
| Open/render PDF | PDFium (WASM) | EXTRACT |
| Text selection/search, outline, thumbnails | PDFium + build | EXTRACT + BUILD |
| Annotate (highlight, note, draw, stamp) | GenOffice `apps/pdf` / OpenSeal crates | EXTRACT |
| Form filling (AcroForm) | PDFium | EXTRACT |
| Merge/split/rotate/compress/watermark | GenOffice pipelines | EXTRACT |
| PDF → DOCX/XLSX/PPTX, images, OCR | GenOffice conversion pipelines | EXTRACT + VERIFY |
| Redaction (true content removal) | — | **BUILD** (must not be a black box) |
| Compare two PDFs | — | BUILD |
| Sign | see §6 | — |

---

## 5. Sign — full signature capacity (primary requirement)

Sources: `CasualOffice/openseal` (Rust signing engine + service, Apache-2.0,
pre-alpha) and `pyhanko-verifier` (MIT) as the **independent** oracle.
Frappe holds the envelope, workflow and audit; **never** the private key.

### 5.1 Architecture (non-negotiable)

```
Browser (Sign app)           Signing service (separate container, no DB creds)
  envelope UI  ──HTTPS──▶    OpenSeal: PAdES sign, TSA client, OCSP/CRL,
  field placing              key access via PKCS#11 / HSM / sealed keystore
        │                          │
        │ Frappe (envelope,        │ signed PDF + evidence
        │ audit, permissions)  ◀───┘
        ▼
  pyHanko verifier (independent container): validates every produced signature
```

- Keys live in the signing service only (PKCS#11/HSM for real, encrypted
  keystore with per-key passphrase for dev). No key material in Frappe DocTypes,
  no key in the browser, no key in an environment variable of the web app.
- The signing endpoint **stays disabled** until the verification gates in §5.4
  pass. It must keep refusing rather than degrade.

### 5.2 Capability matrix

| Capability | Standard | Source | Action |
|---|---|---|---|
| PAdES B-B (basic) | ETSI EN 319 142-1 | OpenSeal | EXTRACT + VERIFY |
| PAdES B-T (timestamp) | RFC 3161 TSA | OpenSeal TSA client | EXTRACT + VERIFY |
| PAdES B-LT / B-LTA (LTV, archival) | DSS + VRI, document timestamp | OpenSeal | EXTRACT (pre-alpha) |
| Visible signature field | page placement, appearance, reason/location | OpenSeal + Sign UI | EXTRACT + BUILD UI |
| Invisible signature | integrity only | OpenSeal | EXTRACT |
| Multi-signer | sequential + parallel, per-signer fields | envelope workflow | **BUILD** (Frappe side) |
| Signing order / reminders / expiry | workflow | Frappe | **BUILD** |
| Drag-and-drop fields | signature, initials, date, text, checkbox | Sign app | **BUILD** |
| Certificate validation | chain, trust store, expiry, key usage, revocation | pyHanko | EXTRACT |
| Qualified/identity verification | ETSI trust lists, QES providers | pyHanko + provider | VERIFY (jurisdiction-dependent) |
| Tamper evidence | detect post-sign edits | pyHanko diff/verify | EXTRACT |
| Audit certificate | who, when, IP, document hash, TSA proof | Frappe audit log | **BUILD** |
| Stamp/seal (organisational) | visible company seal | OpenSeal | EXTRACT |
| Bulk send | one template, many recipients | Frappe | BUILD (slice 2) |
| Archive & retention | evidence package export | Frappe + DSS | BUILD |

### 5.3 What must exist before the first legally meaningful signature

1. Trust store with the CA bundle and TSA certificates.
2. Time source that is not the app server (TSA).
3. Revocation checking that fails closed (no OCSP reachable → do not claim LTV).
4. Independent verification: every signature produced is verified by pyHanko in
   CI, on a fixture corpus, before release.
5. Key custody documented: who can use the key, where it lives, how it rotates.

### 5.4 Gates (all must pass to enable signing in production)

- [ ] Signature on 10 fixture PDFs verifies in Adobe Acrobat, pdfsig and pyHanko.
- [ ] B-T signature verifies after the signing certificate expires (LTV proof).
- [ ] Editing a signed byte fails verification.
- [ ] Revoked certificate is rejected.
- [ ] Key never appears in a request body, log, DB row or browser bundle.
- [ ] Envelope audit trail reconstructs every action with hashes.

---

## 6. Pages / Notes — Umo

`umodoc/editor` (MIT), Vue 3 + Tiptap — the only editor that fits the Vue shell
natively. Not a DOCX engine.

| Capability | Source | Action |
|---|---|---|
| Rich text, headings, lists, tables, code blocks | Umo | EXTRACT |
| Images, video, attachments | Umo + Drive upload | EXTRACT + ADAPT |
| Callouts, toggles, task lists | Umo | EXTRACT |
| Markdown paste/export | Umo | EXTRACT |
| Page tree / nested pages | — | BUILD (Frappe DocType) |
| Backlinks / mentions | Umo mentions + build | ADAPT + BUILD |
| Canvas / whiteboard | BlockSuite (MPL-2.0) | OPTIONAL, later |

---

## 7. Shell, Drive, Mail, Calendar, Meet — reuse, with one exception

All **REUSE** from the Suite fork already running. The exception is the editor
entry points: wherever the shell today opens OnlyOffice (Writer, Sheets, Slides),
the new product routes to the owned bundle instead, per deployment profile.

| App | Change |
|---|---|
| Drive | none; gains "Edit in Writer/Sheets/Slides" that opens the owned bundle |
| Mail | none at code level; attachments open in the owned editors |
| Calendar | none |
| Meet | none |
| Admin | per-site setting: `owned_editors = 1` |

---

## 8. Cross-platform extraction

### 8.1 Web (now)

The Suite SPA. Editor bundles: one per engine, same-origin, ESM, lazy-loaded
through `frontend/src/bridges/`. No iframes.

### 8.2 Desktop — Casual Desktop (Tauri 2)

| Concern | Source | Action |
|---|---|---|
| Window, menu, updater | `CasualOffice/desktop` `apps/shell/src-tauri` | ADAPT |
| Native file dialogs, drag-in/drop-out, file associations | Tauri plugins | ADAPT |
| Auth | Tauri opens the Suite login in a secure webview; token in OS keychain | BUILD |
| Offline file cache + sync queue | — | BUILD |
| Deep links (`hackabi://writer/...`) | Tauri deep-link plugin | BUILD |

### 8.3 Mobile — Capacitor 8 + AFFiNE patterns

| Concern | Source | Action |
|---|---|---|
| WebView shell, safe areas, keyboard | existing Android shell + Suite PWA | ADAPT |
| Native share/open-with | AFFiNE `apps/android` patterns | ADAPT |
| Push (mail, calendar, signature requests) | FCM + Suite service worker | BUILD |
| Offline cache | IndexedDB (documents, thumbnails) | BUILD |
| Per-app mobile layouts | Suite already has mobile trees; audit per app | VERIFY |

Mobile is not "the web in a frame": each app gets a pass against the existing
`MOBILE-AUDIT.md` defect classes (tap targets, overlays vs back, keyboard).

---

## 9. AI — GenOffice patterns, Frappe governance

| Capability | Source | Action |
|---|---|---|
| Document Q&A over the open file | GenOffice agents | ADAPT |
| Rewrite/summarise/translate selection | GenOffice prompts | ADAPT |
| Formula generation (Sheets) | GenOffice + Univer schema | ADAPT |
| Slide outline → deck | GenOffice | ADAPT |
| Summarise a PDF | GenOffice | ADAPT |
| Tool calls (read/save) | Frappe permission layer | BUILD (audited) |
| Consequential actions (send/share/delete/sign) | explicit confirmation | BUILD (never automatic) |

Exclude `ee/` (separately licensed) from GenOffice extraction.

---

## 10. Delivery order (shortest path to a product people can use)

| # | Milestone | Contents | Gate |
|---|---|---|---|
| M1 | Address + shell | office.hackabi.com live, cert, site, 12 apps | **DONE** |
| M2 | Writer ship | commit DOCX slice, CI bundle job, corpus, conflict/permission tests | 25-file corpus, 0 loss |
| M3 | Sheets | bundle + XLSX serializer + corpus | formulas/charts survive |
| M4 | Slides | bundle + PPTX preservation + presenter | theme/media survive |
| M5 | PDF | viewer, annotate, convert, redact | render parity |
| M6 | Pages | Umo + page tree | — |
| M7 | Sign | service + envelope + verifier gates | §5.4 all green |
| M8 | Mobile parity | per-app audit, share/open-with, push | all apps usable on a phone |
| M9 | Desktop | Tauri shell, native dialogs, offline | install + open + save |
| M10 | Collaboration / offline | Hocuspocus compatibility or replacement | two browsers, one doc |

M2 is the only milestone that changes "can I actually work here". Everything
else adds surface.

---

## 11. Rules that keep it one product

1. One shell, one login, one Drive, one permission model.
2. One serializer per format; unknown OOXML parts are preserved or the save warns.
3. Editors never touch Frappe directly — only the `EditorTransport`.
4. Bundles are built by CI, from pinned commits, and never hand-assembled.
5. A feature is "done" only with a corpus test or an explicit, documented limit.
