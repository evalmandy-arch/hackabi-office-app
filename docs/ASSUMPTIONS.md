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
