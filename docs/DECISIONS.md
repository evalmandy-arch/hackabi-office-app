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
