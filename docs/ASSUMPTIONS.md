# T0.0 Assumptions and absent capabilities

Rule 2 of the implementation prompt: if a capability does not exist yet, say so
here. These are findings from discovery, not requests to build them in T0.0.

| Capability expected by the spec | Status | Evidence / note |
| --- | --- | --- |
| Control-plane Frappe app `ho_control` | Does not exist | No directory or DocType found; nearest app is `server/suite/`. |
| Tenant-runtime app `ho_tenant` | Does not exist | No `HO Tenant Settings` Single DocType; only `Suite AI Settings` is per-site. |
| `HO Tenant Settings` / `public_config` / `private_config` / `apply_config` | Do not exist | No `ho_tenant` module; no runtime-config endpoint in `server/suite/`. |
| Cell agent (allowlisted signed operations) | Does not exist | No `cell_agent/` service, no `/health` capacity endpoint. |
| Orchestrator step framework (`check/apply/verify/rollback`) | Does not exist | No job/step runner; no Deployment Job DocType. |
| `suitectl` CLI | Does not exist | No `cli/` directory. |
| API v1 `/api/v1/tenants` etc. | Does not exist | Current API is Frappe under `/api/method/...`; the only `/ai/` console is New API's. |
| SecretStore (File/Vault) | Does not exist | Secrets currently live in `site_config.json`, container env and `.env` files. |
| Tenant-aware collaboration grants (EdDSA, `tid` claims) | Does not exist | `opendoc-share` uses fixed `PUBLIC_BASE`/`FRAPPE_BASE`; no grant issuer/verifier. |
| Per-tenant AI virtual keys and budgets | Partial | `Suite AI Settings` holds one gateway key per site; no virtual-key/budget API. |
| Tenant-scoped Meet rooms/tokens | Partial | One SFU with `sfu_secret` in site config; no `t_<id>__room` namespace or tenant grants. |
| Domain verification / TLS / DKIM automation | Does not exist | Traefik cert resolver on compose labels; DNS records are manual. |
| Quota enforcement (users, storage, AI, Meet, mail) | Partial | `suite` has storage/UI meters; no blocking hooks driven by tenant quotas. |
| Cross-tenant isolation test suite | Does not exist | No `tests/isolation/`; only frontend unit/contract tests. |
| Backup/restore, release rings, offboarding, game day | Do not exist | Manual backups in `/home/ubuntu/backups`; no orchestration. |
| Web console parity with `suitectl` | Does not exist | Admin console in `suite` is product-admin, not platform-operator. |
| Billing / enterprise SSO controls / SBOM | Do not exist | — |
| Mobile push notifications | Not implemented | Firebase credentials absent (carried over from earlier work). |
| Real base image (`hackabi-suite-base:v3@sha256:…`) built and verified end-to-end on arm64 | **Not done in T0.1** | The `release-verify` gate is amd64-only; the private base is arm64-only and Node's `yarn install --check-files` in `bench get-app raven` dies with SIGSEGV under QEMU (run 48761079206). The image half therefore builds the same Dockerfile against a labelled stand-in base, while the site smoke uses the real published image by digest. **This becomes a hard requirement of the T0.7 gate**: the real digest-pinned base image must be built, run `bench version` and start a throwaway site before any release tag is accepted. |
| Dependency advisories in the shipped stack | **Tracked, none critical on the Python side** | `pip-audit --no-deps --disable-pip` on `requirements.lock.txt`: 11 advisories in 6 packages, 0 critical - bleach 6.3.0 (2 fixed in 6.4.0, 1 no fix), oauthlib 4.0.0 (CVE-2026-49272, fixed 4.0.1), opentelemetry-api 1.45.1 (CVE-2026-126360, fixed 1.45.2), orjson 3.11.9 (3, no fix), pdfkit 1.0.0 (no fix), soupsieve 3.0.4 (CVE-2026-126190, fixed 4.0.0). The frontend has 2 critical advisories in `websocket-driver` (shipped via firebase; needs a hostile server) - see `docs/FRONTEND_AUDIT.md`. Frappe v16.66/16.67 do not clear these: `oauthlib~=4.0.0` (4.0.1 allowed, so the lock must move), `orjson~=3.11.5` (no fix published), `pdfkit` unpinned. |
| Two-client editing scenario against the real relay binary | **Not done - hard gate** | Accepted with T0.4 on condition that this runs against the real `opendoc-relay` binary before any cell runs the image. The binary and engine bundle are not in this environment; the owner supplies the relay source or the binary with its checksum. |
| Python dependencies installed with `pip --require-hashes` | **Not done in T0.1** | `server/requirements.lock.txt` was captured with `pip freeze` and pins versions but has no artifact hashes, so `--require-hashes` cannot be used. Hash-generation/verification for every wheel (including transitive deps on Python 3.14) remains an assumption to close before T0.7. |

## Assumptions made during discovery

1. The running host (`152.67.138.246`) and its compose files are the
   authoritative deployment, because the repo README/compose still describe
   `office.hackabi.com` while live routes use `desk.hackabi.com`.
2. "Global" settings means bench-wide (`common_site_config.json`) or
   container-env settings shared across sites; "per-site" means
   `site_config.json` or a Single DocType in the site database.
3. Test fixtures (`suite.localhost`, `localhost`, `desk.hackabi.com` in
   `*.test.ts`) and third-party provider URLs are intentional and should be
   allowlisted rather than changed in T0.2.
4. Secrets were read only through redacting readers; no credential value was
   copied into the discovery documents.
