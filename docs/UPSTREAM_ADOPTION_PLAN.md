# Wholesale adoption of upstream `frappe/suite` v0.1.0

Branch: `adopt-upstream-suite` (worktree `ho-wt-upstream`). Live stays on the
verified Home Office fork until every phase is green and cutover is approved.

## Why
`frappe/drive`, `frappe/meet`, and `frappe/mail` are archived upstream and folded
into `frappe/suite` v0.1.0 (Python >=3.14, Frappe >=16<18 — compatible with our
16.64 stack). Upstream has a full rewrite of Drive (`_core`, WebDAV, Drive Node),
Mail, Meet, Calendar, Sheets, Slides, Writer, plus new modules (`composition`,
`content`, `draw`, `people`). Zero files are byte-identical in shared apps.

## Phases
1. **Import upstream** into `server/` (suite, frontend, pnpm workspace,
   pyproject, build config, frappe-ui submodule at `4fede41a…`). DONE in worktree.
2. **Reproducible frontend build**: replace `yarn` with `pnpm` in CI, use
   `SOURCE_DATE_EPOCH` instead of `Date.now()` for `suiteBuild` so the warm-cache
   gate passes; verify `pnpm install --frozen-lockfile && pnpm build` produces
   `suite/public/frontend`, `suite/www/suite.html`, `service-worker.js`.
3. **Backend deps**: install upstream `pyproject.toml` dependencies into the
   bench env in `server/Dockerfile`; verify `bench migrate` on a fresh scratch
   site (not the live site).
4. **Port Home Office customizations** onto upstream:
   - `ho_tenant` (tenant settings, public config, Flow assistant bootstrap)
   - `customizations/` (Raven Teams merge, Gameplan profile, OAuth2 X-Forwarded-Proto)
   - `flow_ai_adapter` + `Suite AI Settings` / AI gateway / Assistant launcher tile
   - Home Office launcher apps (`admin`, `forms`, `pdf`, `service`, `flow`) and
     custom registry entries (Teams, Chat, Sign, Booking, Assistant)
   - Branding (`homeoffice-login.css`, Home Office logo) and `www/suite.py` boot
   - Engine parity overlays (`0038-suite-parity`, `enterprise_share.css`,
     versioned `current.json` builds) and `unified_office` build scripts
5. **Data safety**: omit upstream's destructive `suite.drive.patches.build`,
   `adopt_drawings`, `cleanup` on the existing site (they require
   `drive_cleanup_backup` and drop legacy Drive tables). Rehearse migration on a
   full production DB copy before any live cutover.
6. **Verification**: unit tests, `check_no_hardcoded_hosts`, `release-verify`,
   seeded `deploy_rehearsal`, scratch-site smoke of Drive/Meet/Mail/Calendar/
   Writer/Sheets/Slides + customizations, then explicit approval for live cutover.

## Status (2026-12-30): DEFERRED

The guarded RC image (`sha256:f6211f04…`, branch `adopt-upstream-suite`) built
and `release-verify` passed, but the production-backup migration rehearsal
failed during scratch site seeding:

`suite/drive/_core/content.py` imports `frappe.storage.url.signed_url_for_blob`.
`frappe.storage` (File Storage v2) exists only on Frappe `develop`
(`17.0.0-dev`); the live base is Frappe `16.64.0` (`v16.64.0` / `version-16`
have no `frappe/storage`). Wholesale adoption therefore requires either a
Frappe 17 base upgrade or a large alpha backport.

Decision 35 (docs/DECISIONS.md in `hackabi-office-app`): stay on Frappe 16.64
with selective upstream ports; defer wholesale adoption until Frappe 17 is
released and stable. The temporary CI backup-export key and Actions secrets
were removed.

## Risks
- Upstream frontend uses pnpm workspace + multiple Vite configs; CI build time
  and reproducibility gates must be re-established.
- Upstream backend introduces new DocTypes/patches and Python deps; migrating an
  existing site requires a full backup + restore rehearsal.
- Engine parity overlays target our fork's editor shell; upstream's newer
  editor surfaces must be reconciled or our engine routes preserved.
