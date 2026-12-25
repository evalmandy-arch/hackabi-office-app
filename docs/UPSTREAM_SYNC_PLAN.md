# Upstream sync plan

Status: read-only analysis. The pins live in
`server/unified_office/upstreams/upstreams.lock.json` (schema 2, generated
2026-11-14); this document records how a sync is planned, not a sync.

## Sources and last-synced commits

"Last synced" is the pinned commit below - the exact tree our patches and
adapters were written against. Anything newer upstream is *unsynced* until it is
compared with the GitHub compare API at sync time.

| Area | Upstream | Pinned commit |
| --- | --- | --- |
| Shell / Drive / Meet / Calendar / Mail (Frappe Suite) | `frappe/suite` | `2a50bee8b8e59068ebb6408e25d45a75e727ec5b` |
| UI kit | `frappe/frappe-ui` | `4fede41aec287fe629d8d3d2041d06b9dbce1046` |
| Editors | `CasualOffice/opendoc` | `5ac261ceadbb0fa0bcbe729ce3c2e20721756949` |
| Editors | `CasualOffice/opencalc` | `88a25229c47a498e42060d9b01fcc7f45bd08b53` |
| Editors | `CasualOffice/openpresent` | `e61277d00ae43e9b0d7af3b292479ba211e32503` |
| Editors | `CasualOffice/docs`, `sheets`, `slides`, `collab` | `77e9530d`, `87a63902`, `2762698e`, `9b2a9a2d` / `32aa4077` |
| Alternative editors | `umodoc/editor`, `dream-num/univer`, `toeverything/blocksuite`, `toeverything/AFFiNE`, `genspark-ai/genoffice` | `aec4e45f`, `c0053df3`, `5cb5cb68`, `9c615502`, `19a389b3` |
| PDF / signing | `storytold/pdfcraft`, `NYLLON-SOFTWARE/SignuDoc` | `ac140f80`, `4d16b882` |
| Desktop / core / design | `CasualOffice/desktop`, `core`, `design-book` | `39fe7096`, `8a72f1b2`, `b75531b8` |
| Univer forks | `CasualOffice/univer-revamp` (sheets/slides) | `3b789729`, `379769f7` |

## Changes by area

For each area the sync review lists upstream commits after the pin (compare API),
then classifies them. The areas and their owners:

- **Drive** (`frappe/suite`, `CasualOffice/core`): file API, permissions,
  storage. Any change to `suite.drive.api.unified.collab_access` breaks the relay
  contract (see `docs/DRIVE_ADAPTER.md`).
- **Security** (all, especially `frappe/suite`, `SignuDoc`, `pdfcraft`,
  `AFFiNE`, the editor parsers): see the separate list below.
- **Meet** (`frappe/suite`): SFU/session code; our deploy pins `sfu_secret`.
- **Calendar** (`frappe/suite`): event model, ICS/CalDAV endpoints - relevant to
  Booking's ICS integration.
- **Editors** (`CasualOffice/*`, `univer`, `umo-editor`): WASM bundles and host
  contracts; our `hosts/*` and patches are written against the pins.

## Conflicts with our branches

| Our work | Branch | Conflicts with |
| --- | --- | --- |
| Host removal / runtime config | `tenant/t0.2-no-hardcoded-hosts` | `frappe/suite` frontend shell, `www/suite.html`, boot data |
| Tenant config | `tenant/t0.3-runtime-config` | `frappe/suite` boot and settings |
| Collab relay + grants | `tenant/t0.4-collab-relay` | `CasualOffice/opendoc` share/relay contract |
| Per-tenant OAuth | `tenant/t0.5-per-tenant-oauth` | `frappe/suite` OAuth client and redirect handling |
| Mobile shell | mobile branches | `frappe/suite` PWA/manifest code |
| Local patches | `server/unified_office/patches/*` | the exact upstream pins above |

A sync must be done area by area on a branch stacked on the tenant branches,
with the patch series re-applied and the collab/tenant gates re-run.

## First six commits to apply on the sync branch

Against the latest release tag `v0.1.0`, these are **not** contained yet (checked
with the GitHub compare API) and must be applied first, in this order:

1. `77ed1f17` fix(security): rate-limit guest collab routes and restrict read-only endpoints (#1550)
2. `4558d54e` fix(security): rate-limit draw and remaining editor routes (#1566)
3. `d0a8b100` feat(composition): site-wide security headers (#1574)
4. `9a7d97ab` fix: register the OAuth client again when this site's address changes
5. `bd4733ed` fix(sheets): one Escape closes the More tools and Borders panels
6. `c56d805b` test: paste base64 past a ModSecurity-size proxy

`9a7d97ab` is **reconciled on the sync branch, not in T0.5**: it changes
`suite/suite_core/frappe_account/oauth.py` and the Frappe Account Settings
DocType, while T0.5's `ho_tenant.oauth_clients.ensure_oauth_client()` owns the
per-site client. The sync branch applies the upstream fix and then extends it
with the tenant domain list.

## Security fixes (separate list)

Tracked separately from features so a security fix is never buried in a sync:

1. `npm audit` / GitHub advisories for every JS upstream at sync time.
2. PDF and document parsers (`pdfcraft`, the WASM editors) - memory-safety advisories first.
3. Auth/OAuth (`frappe/suite`, our `ho_tenant` claims and grants).
4. Signing (`SignuDoc`) - never enabled in production before its gates pass.
5. Our own code: `pip audit`/`npm audit` in the suite repo, and the host lint.

Each sync records the advisory IDs fixed, and any advisory left open with the
reason.

- 2026-12-23T06:22:39Z: docs-only change, to prove the verify gates are skipped while the gate stays green.
