# Architecture decisions revised after live source inspection

## ADR-REV-001 — Frappe Suite itself is the application shell

**Decision:** extend a fork of `frappe/suite`. Do not ship a separate Unified Office Vue shell as a peer product.

**Reason:** Suite already has a `SUITE_APPS` registry, app switcher, shared router, shared SuiteLayout, Frappe UI submodule and seven lazy app modules. The extra `/unified-office` shell duplicates navigation and breaks the user's “one app” requirement.

## ADR-REV-002 — No duplicate OfficeDocument content store

**Decision:** reuse Writer Document, Sheet/Sheet Snapshot, Drive File and existing Drive file content links. Add only editor-session/envelope metadata where needed.

**Reason:** the earlier prototype's OfficeDocument DocType duplicated content identity and persisted raw JSON separately from the existing application models.

## ADR-REV-003 — React islands are acceptable, but no separate app shell

**Decision:** mount Casual Docs, Casual Sheets, Casual Slides and BlockSuite editor runtimes inside the existing Vue route via controlled same-origin custom elements/React roots. Keep Suite navigation/global chrome in Vue/Frappe UI.

**Reason:** several source editors are React. Rewriting them in Vue would be unnecessary greenfield work. An in-page isolated editor element preserves one product experience without requiring an iframe.

## ADR-REV-004 — Casual Docs Vue wrapper is not ready

**Decision:** use the actual React DocxEditor/CasualEditor component through an explicit React host bridge. Umo is reserved for Notes/Pages.

**Reason:** the inspected Vue `renderAsync.ts` throws a “not yet implemented” error.

## ADR-REV-005 — Separate Univer major/minor forks

**Decision:** keep Sheets and Slides editor bundles isolated at first. Sheets uses Univer 0.25.0 and a custom fork pin; Slides uses 0.24.0 and another fork pin.

**Reason:** mixing both package graphs in one workspace can cause duplicate injection tokens, command registries and incompatible types. A migration to a common version can be a later explicit compatibility project.

## ADR-REV-006 — Collaboration protocol is not assumed compatible

**Decision:** do not connect Casual Office's Hocuspocus v2 clients directly to Frappe Suite's v4 provider/server without integration and wire-protocol tests. Use a separate collaboration backend temporarily if necessary, with Frappe-issued scoped auth and the same Suite UX.

## ADR-REV-007 — One canonical serializer per Office format

**Decision:** only one production writer per DOCX/XLSX/PPTX format. Other source engines can import, validate, render or provide compatibility reports until a corpus demonstrates safe parity.

## ADR-REV-008 — Mobile/desktop wrappers are source reuse, not UI duplication

**Decision:** use Casual Desktop Tauri native code; use Capacitor 8 and selected AFFiNE mobile platform patterns. Both run the Suite frontend and the same editor routes.

## ADR-REV-009 — Signing is a high-trust isolated service

**Decision:** OpenSeal is the primary signing-code candidate but remains pre-alpha. Frappe owns workflow metadata; an isolated signing service owns all cryptography and private keys. Production is gated by independent validation and security review.
