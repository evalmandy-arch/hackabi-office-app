# Phase 1 contracts (draft for review)

Status: proposal. Phase 1 code starts only after the owner reviews this file.
Sources: the implementation prompt's T1.x tasks and the discovery notes.

---

## 1. Cell agent operations (T1.3)

The agent runs on the cell host and is the only thing allowed to touch a cell.
It exposes a signed JSON API over HTTPS (and a `/health` endpoint).

### Envelope

```json
{
  "request_id": "uuid",
  "tenant_id": "t_xxxxxxxxxxxx",
  "operation": "site.set_config",
  "params": { "...": "..." },
  "issued_at": 1766400000,
  "idempotency_key": "uuid"
}
```

Headers: `X-HO-Signature: HMAC-SHA256(secret, timestamp + "." + raw_body)`,
`X-HO-Timestamp` (rejected outside a 300 s window), `X-HO-Agent: <cell id>`.
The secret is per cell, from SecretStore.

### Response

```json
{ "request_id": "uuid", "ok": true, "result": { "...": "..." }, "error": null }
{ "request_id": "uuid", "ok": false, "result": null,
  "error": { "code": "site_not_found", "message": "site t_x.internal is not in this cell" } }
```

### Operations (allowlist)

| Operation | Params | Result |
| --- | --- | --- |
| `site.create` | `site_name` (`^t_[a-z0-9]{12}\.internal$`), `admin_email` | `{ site_name }` |
| `site.adopt` | `site_name`, `reason` | `{ site_name }` (read-only checks first) |
| `site.install_apps` | `site_name`, `apps[]` | `{ installed[] }` |
| `site.set_config` | `site_name`, `key`, `value` | `{}` |
| `site.apply_runtime_config` | `site_name`, `config` (the `ho_tenant` payload) | `{ config_version }` |
| `site.migrate` | `site_name` | `{ version }` |
| `site.backup` | `site_name` | `{ backup_ref }` |
| `site.restore` | `site_name`, `backup_ref`, `confirm` | `{}` |
| `site.drop` | `site_name`, `confirm` | `{}` (adopted sites need the T1.8 confirmation flag) |
| `site.status` | `site_name` | `{ running, version, db_size }` |
| `relay.start` / `relay.stop` / `relay.status` | `tenant_id` | `{ container, state }` |
| `routing.upsert` / `routing.remove` | `hostname`, `upstream` | `{}` |
| `smoke.run` | `tenant_id` | `{ checks: [{name, ok, detail}] }` |

Every operation is idempotent under `idempotency_key`; the agent keeps the last
results for 24 h.

---

## 2. SecretStore (T1.2)

```python
class SecretStore(Protocol):
    def put(self, path: str, value: str) -> str: ...   # returns a ref
    def get(self, ref: str) -> str: ...
    def rotate(self, ref: str, value: str) -> str: ...
    def delete(self, ref: str) -> None: ...
```

- Refs look like `secret://<backend>/<path>#<version>`; the registry and logs
  hold refs only, never values.
- `FileSecretStore`: JSON file with 0600 permissions; **refuses to run when
  `ENV=production`**.
- `VaultSecretStore`: Vault/OpenBao KV v2 (`path` → `data`), token from
  `VAULT_TOKEN` or an AppRole login.
- `ho_tenant.secrets.secret_source()` is the site-side consumer; it stays on
  site config until the control plane pushes refs.

---

## 3. Step contract (T1.4)

```python
class Step(Protocol):
    name: str
    def check(self, ctx: StepContext) -> StepResult: ...
    def apply(self, ctx: StepContext) -> StepResult: ...
    def verify(self, ctx: StepContext) -> StepResult: ...
    def rollback(self, ctx: StepContext) -> StepResult: ...

@dataclass
class StepResult:
    ok: bool
    detail: str = ""
    data: dict = field(default_factory=dict)
    retryable: bool = False
```

Rules:
- `check` never writes; it returns what would change (`data["planned"]`).
- `apply` is idempotent: running it twice with the same inputs is a no-op.
- `verify` reads back the applied state and fails if it differs.
- `rollback` undoes `apply` from the recorded journal entry, not from inputs.
- A step that raises is `failed`; a step that returns `retryable` is retried by
  the orchestrator with backoff (max 3).
- Every step run is a `Deployment Job Step` row: `job, name, phase, status,
  started_at, ended_at, detail, data_json`.

Provisioning pipeline order (T1.5): `reserve_tenant`, `create_site`,
`install_apps`, `apply_runtime_config`, `configure_routing`, `configure_flow_provider`,
`smoke_test`, `activate`.

---

## 4. Registry API (T1.6)

### Resources

```
Tenant          id, tenant_id, company_name, status(draft|provisioning|active|suspended|offboarding|deleted|failed),
                plan, cell, release_version, pinned_release, admin_email, region
Tenant Domain   tenant, hostname (globally unique), kind(subdomain|custom), is_primary,
                verification_token, verification_status(pending|verified|failed),
                tls_status(none|pending|issued|failed), mail_enabled, last_checked
Deployment      tenant, cell, site_name, database_name, status, release_version
Service Alloc   tenant, service(ai|collab|meet|storage|mail), ref_id, config, secret_refs
Plan            name, enabled_apps, quotas{users, storage_gb, ai_budget, meet_minutes, mail_per_day}, tier
```

### Endpoints (v1)

```
POST   /api/v1/tenants                       {company_name, admin_email, plan, cell?}
GET    /api/v1/tenants/{id}
DELETE /api/v1/tenants/{id}                  confirmation required
POST   /api/v1/tenants/{id}/domains          {hostname}
GET    /api/v1/tenants/{id}/domains/{hostname}/dns-records
POST   /api/v1/tenants/{id}/domains/{hostname}/verify
POST   /api/v1/tenants/{id}/domains/{hostname}/primary
DELETE /api/v1/tenants/{id}/domains/{hostname}
POST   /api/v1/tenants/{id}/suspend | /resume | /deploy
GET    /api/v1/jobs/{id}
```

### Error taxonomy

```json
{ "error": { "code": "validation_error", "message": "hostname is reserved",
             "details": { "field": "hostname" } } }
```

| Code | HTTP | Meaning |
| --- | --- | --- |
| `validation_error` | 422 | input rejected by the schema or a domain rule |
| `not_found` | 404 | no such tenant/domain/job |
| `conflict` | 409 | hostname or tenant already exists |
| `unauthorized` | 401 | missing/invalid token |
| `forbidden` | 403 | authenticated but not allowed |
| `agent_unavailable` | 503 | the cell agent did not answer (retryable) |
| `agent_error` | 502 | the agent refused an operation (see its `error.code`) |
| `job_failed` | 409 | the deployment job ended in `failed` |
| `rate_limited` | 429 | too many requests |

Codes are stable; messages are not.

---

## 5. Walking skeleton with fakes

Goal: `suitectl tenant add acme.test --wait` against a fake cell, end to end,
before any real cell work.

```
ho_control (Frappe app)
  registry DocTypes: Tenant, Tenant Domain, Deployment Instance, Plan, Service Allocation, Deployment Job, Deployment Job Step
  api.py (v1 endpoints above)
  orchestrator.py: runs the T1.5 pipeline as Step objects
  agent_client.py: HTTPS client for the cell agent

FakeCellAgent (tests/fakes/cell_agent.py)
  in-process, records every operation, simulates slow/failing steps

FileSecretStore (dev only)
Scratch MariaDB + Redis (the local verify bench)
```

Skeleton steps:
1. `POST /api/v1/tenants` reserves the tenant and returns a job id.
2. The orchestrator runs `create_site -> install_apps -> apply_runtime_config ->
   configure_routing -> smoke_test -> activate` against `FakeCellAgent`.
3. `GET /api/v1/jobs/{id}` shows each step with its journal entry.
4. Re-running `deploy` is a no-op; killing the worker mid-pipeline resumes from
   the last completed step.
5. `suitectl tenant add` wraps 1-3 with `--wait`.

Exit criterion for the skeleton: the Phase 1 gate test (add/remove/resume/
idempotent) passes against fakes, then the same pipeline runs against one real
cell.

---

## 6. Frappe Press and Agent - one-to-two-day evaluation

Questions to answer before the contracts are frozen:

- **Frappe Press**: what it provides for multi-site provisioning (site lifecycle,
  backups, app installation, routing), which pieces we can reuse instead of
  writing them in `ho_control`, and what it assumes (bench layout, single
  region, its own UI/DB). Deliverable: a table of reuse / extend / replace.
- **Agent**: its agent protocol, tool registration and permissions model,
  compared with our cell-agent allowlist and signed envelope. Decide whether
  our cell agent can be an Agent with a small tool set, or stays a standalone
  service.
- Both are read-only evaluations of pinned checkouts; no code is written in
  Phase 1 before they are recorded here.

Timebox: two days, recorded in this file with the pinned SHAs evaluated.

### Evaluation result (1-day timebox, 2026-12-25)

Read-only review of `frappe/press` (`develop`, README) and `frappe/agent`
(`develop`, README); no code copied from either repository.

| Area | Frappe Press / Agent | Our design | Decision |
| --- | --- | --- | --- |
| Site lifecycle (create, install apps, migrate, backup, restore, drop) | Press DocTypes + Agent Flask endpoints against a bench directory | `site.*` operations on the cell agent allowlist | **Reuse the operation set**, implement in our cell agent |
| Control plane | Press is a Frappe app with its own DB, dashboard, billing, marketplace and Ansible server management | `ho_control` registry + v1 API + `suitectl` | **Replace**: Press brings unrelated billing/marketplace/Ansible machinery |
| Agent protocol | Flask HTTP + CLI, shared-secret Press↔Agent auth, bench-path oriented | Signed HMAC-SHA256 envelope, 300 s timestamp window, 24 h idempotency cache, explicit allowlist, per-cell secret from SecretStore | **Keep standalone**: stronger auth and tenant/cell isolation; borrow CLI ergonomics |
| Backups and job journal | Scheduled backups and Press job records | Encrypted `tar \| age` backups + `Deployment Job Step` journal | **Reuse the idea**, keep our encrypted pipeline |
| Custom domains, TLS, mail, routing | Press domain/TLS via its own DNS and cert flow | Registry-owned domain verification + `routing.upsert` on cell agent; mail out of launch scope | **Replace** (domain rules are tenant-contract specific) |

Conclusion: do not deploy Press or Agent in Phase 1. The walking skeleton uses
`FakeCellAgent`; the real cell agent implements the allowlisted `site.*`, `relay.*`,
`routing.*` and `smoke.run` operations with our signed envelope. Revisit Press
only if dedicated-tier billing/self-serve dashboard becomes a launch requirement
(planned post-launch).
