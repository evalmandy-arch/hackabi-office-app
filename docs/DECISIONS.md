# T0.0 Decisions

| # | Decision | Why | Alternatives considered |
| --- | --- | --- | --- |
| 1 | Discovery branch `docs/t0-discovery` was created from the deployed HEAD `e508d00` of `office/engine-file-entry`, not from `main`. | The deployed revision is the honest product state; `main` may lag the fixes verified in production. | Branch from `main` (rejected: would document a state that is not running). |
| 2 | The live host's compose files and container env are treated as authoritative over the checked-in `scripts/bench/README.md` and `office-compose.yml`. | Those docs still say `office.hackabi.com`; live routes say `desk.hackabi.com`. | Trust repo (rejected: would produce false findings). |
| 3 | No application code was changed in T0.0; only `docs/` was added. | The prompt's discovery task produces evidence, not fixes; fixes are T0.2–T0.6. | Start fixing hosts immediately (rejected: violates "discover before building"). |
| 4 | Build reproducibility was measured in the existing `/tmp/spa-build` workspace with `sudo rm -rf` between runs, using the same `node:22-bookworm-slim` + `yarn build` command the deploy uses. | It is the actual build; a clean output directory makes the comparison meaningful. | Build twice without cleaning (rejected: root-owned stale assets caused `Permission denied` and invalidated the comparison). |
| 5 | Secrets were redacted at read time; only key names and non-secret values were recorded. | Rule 6: no secrets in repo, logs or error messages. | Print raw `site_config.json` (rejected). |
| 6 | Hardcoded host findings are mapped to T0.2–T0.6 rather than fixed here. | Discovery acceptance requires a planned fix reference for each finding. | Leave findings unmapped (rejected: fails acceptance). |
| 7 | Build artifacts (`*.tgz`) already untracked in the repo were left untouched. | They are deploy inputs from prior engine work, not source for this task. | Delete them as cleanup (rejected: potential user work). |
| 8 | The standalone WordPress marketing site (`server/wordpress/`) is recorded as out of scope. | It is a separate `hackabi.com` marketing property, not a tenant suite app; tenantizing it was not requested. | Fold it into T0.2/T0.3 (rejected: scope guard rule 9). |
| 9 | Test fixtures, third-party provider URLs, local BYOK model presets and dev-loopback addresses are allowlisted, not mapped to a fix. | They are intentional and cannot leak tenant data. | Treat every `localhost`/`https://` literal as a finding (rejected: noise, would break tests). |

## T0.1 decisions and build fixes

| # | Decision / fix | Why | Alternatives |
| --- | --- | --- | --- |
| 10 | Added a repo-level canonical `apps.json` pinning Frappe 16.64.0 (`d55593311…`) and every app by commit SHA. The live site's `sites/apps.json` is **not** edited in Phases 0–1. | Rule 13 protects production; the stale live pin will be reconciled in T1.8 after a verified backup. | Patch the live file now (rejected: production change without backup/approval). |
| 11 | Pinned the frontend toolchain to Node 24 (CI `setup-node`, image `node:24-bookworm-slim`, `engines.node >=24`) to match production's Node 24.14.0. | Updated T0.1 explicitly requires the build Node major to match production, not the previous CI Node 22. | Keep Node 22 (rejected: violates the updated spec). |
| 12 | Added `server/requirements.lock.txt` from the live bench's `pip freeze` on Python 3.14.10 and pinned `reportlab==4.5.1` in the Dockerfile instead of a range. | T0.1 requires a Python lockfile and exact dependency pins. | Leave `reportlab>=4.0,<5` (rejected: non-reproducible). |
| 13 | Added BuildKit cache mounts for pip, apt and yarn plus registry `cache-from`/`cache-to` in `container.yml`. | T0.1 item 5; no Dockerfile previously used a cache mount. | Keep manual `rm -rf` cache deletion (rejected: no warm-cache benefit). |
| 14 | Release identity is `VERSION` (0.1.0) plus the commit SHA: `v<version>-sha-<sha>` tags for the image, SPA and APK. `latest`/`android-latest` remain only for the current live download page. | T0.1 item 7: cells must never reference a moving tag. | Reference `:latest` from cells (rejected: unsafe). |
| 15 | `verify_reproducible.sh` builds as the calling non-root user (`--user uid:gid`) in a private `/tmp` workspace. | T0.1 fix for the root-owned `/tmp/spa-build` directory found in discovery. | Reuse `/tmp/spa-build` as-is (rejected: root-owned, cleanup failed). |
| 16 | `release-manifest.json` and `dist/` are gitignored. | Generated artifacts must not be committed; the manifest is produced from `apps.json`, the asset hash map and the image digests. | Commit each manifest (rejected: noise and merge conflicts). |
| 17 | The backend-image half of the reproducibility gate runs in CI where the private base image and GHCR token exist; locally it skips with an explicit reason. | The base image is not present on the host and cannot be pulled without credentials. | Pull the 6.5 GB private base during discovery (rejected: credentials/scope). |
