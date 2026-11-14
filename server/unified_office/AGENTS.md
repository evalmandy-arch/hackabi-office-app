# Unified Office — coding-agent contract

You are implementing the product inside a controlled fork of `frappe/suite`. Read `README.md`, `docs/REPOSITORY-RECONNAISSANCE.md`, `docs/APP-BY-APP-EXTRACTION.md`, `docs/DECISION-REVISIONS.md`, and `upstreams/upstreams.lock.json` before coding.

## Mandatory workflow
1. Work only against the exact pinned SHAs in `upstreams/upstreams.lock.json`. Never silently advance a source.
2. Before implementing a feature, locate its existing source code and tests. Record exact path, package and license.
3. Prefer in order: existing Frappe Suite code → direct package reuse → source extraction/adapter → service integration → new implementation only for a demonstrated gap.
4. Every feature task must list reused files/exports, modifications, new code required, and a test proving the gap.
5. Keep the product shell in `frappe/suite/frontend`; do not add a second application shell. Extend `frontend/src/apps/registry.ts` and existing route modules.
6. Reuse Writer Document, Sheet/Sheet Snapshot, Drive File and existing APIs. Do not create a parallel generic content store.
7. Keep one authoritative serializer/writer per file format. Preserve unsupported OOXML parts or warn/block; never silently drop data.
8. Keep editor runtimes isolated when React/Vue or incompatible Univer versions require it. Use same-origin custom elements/React roots, not iframes by default.
9. Do not assume Hocuspocus v2 and v4 are compatible. Test wire/auth/persistence compatibility.
10. AI inherits Frappe user/tenant permissions; tool calls are audited; email send/share/delete/sign require explicit authorization/approval.
11. OpenSeal is pre-alpha. Never enable signing in production until key isolation, PAdES validation, timestamp, revocation, audit and independent verification gates pass.
12. Preserve license files, NOTICE, attribution and third-party notices. Exclude GenOffice `ee/` and AFFiNE's separately licensed backend/native paths unless legal approval exists.

## Definition of done
- Unit + integration + E2E tests pass in the pinned Frappe/Suite environment.
- Office format fixture round-trip tests show no unexplained loss.
- Permissions enforced on API, file, websocket, editor and AI-tool boundaries.
- Accessibility/mobile performance checks pass for affected routes.
- No duplicate shell, file store, collaboration store or serializer is introduced.
- Upstream pin and extracted-source provenance are updated.
