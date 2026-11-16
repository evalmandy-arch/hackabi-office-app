# Engine decision: which engines back Writer, Sheets and Slides

Status: **ACCEPTED 2026-11-15 — opendoc / opencalc / openpresent, host I/O bridge built in**
Evaluated: 2026-11-15 against `opendoc` @ `5ac261c`, `opencalc` @ `88a2522`,
`openpresent` @ `e61277d`, and `genspark-ai/genoffice` @ `main` (2026-11-15).
Owner sign-off: owner answered “Keep CasualOffice (Recommended)” in the
engine‑decision question; this record is the plan of record.

This replaces the speculation pattern — engines are chosen against the Suite's
hard constraints, not against which demo looks best.

## The constraints (from the product charter)

The Suite is one product. Every editor must:

- mount inside the Suite shell (no second app shell, no second file store,
  no sign-in of its own);
- receive bytes from Drive, return bytes to Drive, through something the host
  can authenticate and authorize — never an unauthenticated browser download;
- work in a browser now, and on mobile/desktop as a WebView later;
- ship under Apache-2.0-compatible terms with no `ee/`, no brand-locked
  AI stack, and no mystery about who we can distribute to;
- be pinned as a commit and built by CI, never hand-assembled.

## Candidate A — CasualOffice (opendoc / opencalc / openpresent)

Apache-2.0, Rust engines compiled to WebAssembly, one web app per engine,
`<opendoc-editor>`-style custom element and an iframe embed, one shared
postMessage host contract (contract v1: 273 commands, 15 value families,
11 events, 9 refusal codes), roles and chrome tokens, `?hostOrigin=`
allowlist, sandbox-tokens-by-capability.

**What exists today (measured, not taken from the README)**

- Embed ships: `@casualoffice/opendoc-editor@0.1.0` on npm under `next`
  (not `latest`), pre-release. The element declares `mode`, `can`, `chrome`,
  `editor-src`, `frame-title` — no document attribute, by design (`editor-src`
  may carry the editor's own query params).
- The editor is served as **static assets** the host serves itself; no server
  behind it; nothing phoned home; collaboration relay is a separate opt-in.
- **Missing — and this is the point of the pivot:** no host document I/O.
  `file.export.*` hands the file to the visitor as a download. There is no
  `open(bytes)` and no export-returns-bytes in the contract. A Suite Save
  today would be a browser Download button. We build that bridge into the
  engines (approved 2026-11-15), as a small patch applied at build time
  against pinned commits, with provenance in `upstreams.lock.json`.
- Docs: `.docx`/`.odt` open, `.docm` refused, unedited files round-trip byte
  for byte, PDF import + export, loss reports on open/save, deterministic
  layout regression-tested against a fixture corpus (their corpus is better
  than ours today; ours needs to keep up).
- Unproven at our scale: 41 stars, pre-1.0 everywhere, rendering diagnostics
  untested against our real files — hence the 25-class corpus gate before
  anything ships.

**Why it fits Suite**: the delivering artifact is already a browser engine:
WASM in a static page, no Electron, no Node-only private packages, no AI
surface, license boundary not needed (there is no ee/ tree). The build gate
(pinned commit → bun/rust build → artifact) already works in our repo. The
same bridge pattern covers Sheets (opencalc) and Slides (openpresent) with
no additional per-app surgery.

**Cost**: build the host I/O contract ourselves (one family of commands —
`host.io.open`, `host.io.export` — plus the wiring in the Suite host), plus
concordare the corpus. Estimate: days, not weeks.

## Candidate B — GenOffice (genspark-ai/genoffice)

Apache-2.0 core, `ee/` separately licensed (currently empty; we must not
touch it). Desktop apps for macOS/Windows/Linux (Electron). 12.4k stars; the
real distribution story. Six apps: Docs, Sheets, Slides, PDF, Markdown, HTML.
AI-first product: every app ships the AI panel, agent-core and a Genspark
proxy default. ~1.4k commits; the handlers of the OOXML I/O are pure TS.

**What this is**: a desktop suite, not a web embed. Its Docs editor is
React 19 + TipTap 3.31 + `@genoffice/docx-engine` (pure TS, jszip) with a
headline "paragraph-patch save" that writes back only edited paragraphs
byte-preserved. Sheets is Univer + an in-house Rust `.xlsx` engine (a native
sidecar for workbook ops), Slides is `pptx-engine` + `pptx-render` (TS).<br>
Private workspace packages (`private: true`, versions `0.1.0`, star
dependencies) — nothing published to npm; we pin the monorepo.

**Strengths (honest)**

- The most battle-tested DOCX handling on this list (users, not fixtures);
  byte-preserving round trip has a real corpus behind it.
- Its CLI and MCP server are agent-grade (`docs compare`, `create --from`,
  headless `render`); genuinely useful for server-side and CI conversion.
- WPS-Pro feature density is far ahead of today's state of both casual
  engines (Mailings, content controls, equations, ink).

**Why it does not fit Suite right now**

- No host contract at all: no postMessage surface, no iframe story, no
  bytes-in/bytes-out bridge; every app assumes Electron preload → IPC → main
  → fs. Reaching Drive storage means porting three apps' I/O layers by hand
  and tracking that port upstream forever.
- The product's centre of gravity is its AI panel. We would either ship an
  AI product of someone else's design (with their code, their defaults, and
  their proxy base URL), or spend real effort extracting the engines from the
  shell anyway. This suite is not ours to ship whole.
- `ee/` discipline: permanently exclusion, license boundary maintenance.
- Sheets' Rust sidecar (workbook ops) is a native node module; WASM
  compatibility is not established, while opencalc is WASM-native.
- Distribution shape is wrong for mobile/desktop WebViews; the apps are
  installers, not a shared engine.
- Porting docs/sheets/slides separately means three adaptation efforts
  instead of one bridge family applied three times.

**What we take from it**: the feature matrix and the policy "only the edited
parts get rewritten". Both are already adopted ideas; the engine we ship does
it as its storage strategy.

## Head to head

| Criterion | CasualOffice | GenOffice |
|---|---|---|
| Shape that matches web + mobile + desktop WebViews | iframe/custom element + static assets | Electron-only apps |
| Bytes in/out for Suite storage | **missing — we build the contract** | missing too, plus IPC port |
| License hygiene | Apache-2.0 only, no ee boundary | Apache-2.0 core + ee/ forever excluded |
| Build reproducibility from pin | rust + bun, same as current pipeline | monorepo npm `*` workspaces, Electron toolchain |
| Fidelity approach | deterministic engine, loss reports | battle-tested OOXML I/O, paragraph-patch |
| Collaboration | OT experiment, contract v1 | none portable |
| AI surface | none required | woven into every app |
| Distribution | one self-hosted static path | desktop installers per OS |
| Our storage/auth reuse | `editorHost.ts` + `unified.py` unchanged | would be a per-app adapter |

## Risks and mitigations (CasualOffice path)

| Risk | Mitigation |
|---|---|
| Engine young / pre-1.0 renders regress | 25-class corpus + `docx-part-diff.py` as a merge gate; compatibility report read on every open/save |
| Small community, unreviewed | pin, audit diffs of the pin, document provenance |
| Host I/O bridge is our design | model on their command registry + refusal codes; same flag shape as capability sets |
| Save bytes flow | patch adds one export command; semantics match their `export` event; host then POSTs `save_docx` with SHA-256 |

## Decision

**Adopt the CasualOffice engines** (opendoc for DOCX, opencalc for XLSX,
openpresent for PPTX) and **build the upstream host-I/O contract** into
them, wired to Drive storage with optimistic concurrency. Casual Docs is
retired from the DOCX path once OpenDoc passes the corpus gate; Casual
Sheets/Slides never land.

**GenOffice is rejected as the Suite's editor family right now** on shape,
licensing hygiene and storage/auth fit, not on quality. It is used as
reference for the feature matrix. Optionally, later, a sandboxed
`genoffice` CLI worker may serve server-side conversion jobs (PDF↔Office)
behind its own decision record — not a browser path, not now.

Open follow-ups: fidelity corpus for opencalc/openpresent; desktop packaging;
PDF milestone.
