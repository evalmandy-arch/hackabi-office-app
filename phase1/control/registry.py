"""Registry data model and error taxonomy (T1.6).

Resources: Tenant, Tenant Domain, Deployment, Service Allocation, Plan,
Deployment Job, Deployment Job Step. Stores secret refs only, never values.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

HOSTNAME_RE = re.compile(r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$")
TENANT_ID_RE = re.compile(r"^t_[a-z0-9]{12}$")

ERROR_STATUS = {
    "validation_error": 422,
    "not_found": 404,
    "conflict": 409,
    "unauthorized": 401,
    "forbidden": 403,
    "agent_unavailable": 503,
    "agent_error": 502,
    "job_failed": 409,
    "rate_limited": 429,
}


class APIError(Exception):
    def __init__(self, code: str, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}
        self.status = ERROR_STATUS.get(code, 500)

    def to_dict(self) -> dict[str, Any]:
        return {"error": {"code": self.code, "message": self.message, "details": self.details}}


def validate_hostname(host: str) -> str:
    host = host.strip().lower().rstrip(".")
    if not HOSTNAME_RE.match(host):
        raise APIError("validation_error", "invalid hostname", details={"field": "hostname"})
    return host


def validate_tenant_id(tid: str) -> str:
    if not TENANT_ID_RE.match(tid):
        raise APIError("validation_error", "invalid tenant_id", details={"field": "tenant_id"})
    return tid


@dataclass
class Plan:
    name: str
    enabled_apps: list[str]
    quotas: dict[str, Any] = field(default_factory=dict)
    tier: str = "standard"


DEFAULT_PLAN = Plan(
    name="launch",
    enabled_apps=["drive", "writer", "sheets", "slides", "meet", "ai", "flow"],
    quotas={"users": 25, "storage_gb": 100, "ai_budget": 100, "meet_minutes": 600, "mail_per_day": 0},
    tier="dedicated",
)


class Registry:
    """SQLite-backed registry; ':memory:' is used by tests."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self.db = sqlite3.connect(db_path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS tenant (
                id TEXT PRIMARY KEY, tenant_id TEXT UNIQUE NOT NULL,
                company_name TEXT NOT NULL, status TEXT NOT NULL,
                plan TEXT NOT NULL, cell TEXT NOT NULL,
                release_version TEXT NOT NULL, pinned_release TEXT,
                admin_email TEXT NOT NULL, region TEXT, created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tenant_domain (
                tenant TEXT NOT NULL, hostname TEXT UNIQUE NOT NULL,
                kind TEXT NOT NULL, is_primary INTEGER NOT NULL DEFAULT 0,
                verification_token TEXT NOT NULL,
                verification_status TEXT NOT NULL DEFAULT 'pending',
                tls_status TEXT NOT NULL DEFAULT 'none',
                mail_enabled INTEGER NOT NULL DEFAULT 0,
                last_checked REAL
            );
            CREATE TABLE IF NOT EXISTS deployment (
                tenant TEXT NOT NULL, cell TEXT NOT NULL,
                site_name TEXT NOT NULL, database_name TEXT NOT NULL,
                status TEXT NOT NULL, release_version TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS service_allocation (
                tenant TEXT NOT NULL, service TEXT NOT NULL,
                ref_id TEXT, config TEXT NOT NULL DEFAULT '{}',
                secret_refs TEXT NOT NULL DEFAULT '[]',
                PRIMARY KEY (tenant, service)
            );
            CREATE TABLE IF NOT EXISTS plan (
                name TEXT PRIMARY KEY, enabled_apps TEXT NOT NULL,
                quotas TEXT NOT NULL DEFAULT '{}', tier TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS deployment_job (
                id TEXT PRIMARY KEY, tenant TEXT NOT NULL,
                kind TEXT NOT NULL, status TEXT NOT NULL,
                created_at REAL NOT NULL, ended_at REAL, detail TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS deployment_job_step (
                job TEXT NOT NULL, name TEXT NOT NULL, phase TEXT NOT NULL,
                status TEXT NOT NULL, started_at REAL NOT NULL, ended_at REAL,
                detail TEXT NOT NULL DEFAULT '', data_json TEXT NOT NULL DEFAULT '{}'
            );
        """)
        self.db.execute(
            "INSERT OR IGNORE INTO plan (name, enabled_apps, quotas, tier) VALUES (?,?,?,?)",
            (DEFAULT_PLAN.name, json.dumps(DEFAULT_PLAN.enabled_apps), json.dumps(DEFAULT_PLAN.quotas), DEFAULT_PLAN.tier),
        )
        self.db.commit()

    def _row(self, sql: str, args: tuple[Any, ...] = ()) -> dict[str, Any]:
        row = self.db.execute(sql, args).fetchone()
        return dict(row) if row else {}

    def _rows(self, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def create_tenant(self, *, company_name: str, admin_email: str, plan: str = DEFAULT_PLAN.name,
                      cell: str = "cell-0") -> dict[str, Any]:
        if not company_name or "@" not in admin_email:
            raise APIError("validation_error", "company_name and admin_email are required")
        prow = self._row("SELECT * FROM plan WHERE name=?", (plan,))
        if not prow:
            raise APIError("validation_error", f"unknown plan {plan}", details={"field": "plan"})
        ident = "t_" + uuid.uuid4().hex[:12]
        row = {
            "id": ident, "tenant_id": ident, "company_name": company_name,
            "status": "draft", "plan": plan, "cell": cell,
            "release_version": "0.1.0", "pinned_release": None,
            "admin_email": admin_email, "region": None, "created_at": time.time(),
        }
        self.db.execute("""INSERT INTO tenant
            (id, tenant_id, company_name, status, plan, cell, release_version, pinned_release, admin_email, region, created_at)
            VALUES (:id, :tenant_id, :company_name, :status, :plan, :cell, :release_version, :pinned_release, :admin_email, :region, :created_at)""", row)
        self.db.commit()
        return row

    def get_tenant(self, ident: str) -> dict[str, Any]:
        row = self._row("SELECT * FROM tenant WHERE id=? OR tenant_id=?", (ident, ident))
        if not row:
            raise APIError("not_found", f"tenant {ident} not found")
        row["domains"] = self._rows("SELECT * FROM tenant_domain WHERE tenant=?", (row["id"],))
        row["deployments"] = self._rows("SELECT * FROM deployment WHERE tenant=?", (row["id"],))
        row["service_allocations"] = self._rows("SELECT * FROM service_allocation WHERE tenant=?", (row["id"],))
        return row

    def set_tenant_status(self, ident: str, status: str) -> dict[str, Any]:
        self.get_tenant(ident)
        self.db.execute("UPDATE tenant SET status=? WHERE id=?", (status, ident))
        self.db.commit()
        return self.get_tenant(ident)

    def delete_tenant(self, ident: str, *, confirm: bool) -> None:
        self.get_tenant(ident)
        if not confirm:
            raise APIError("validation_error", "confirm=true is required", details={"field": "confirm"})
        self.db.execute("""DELETE FROM deployment_job_step WHERE job IN
            (SELECT id FROM deployment_job WHERE tenant=?)""", (ident,))
        for table in ("tenant_domain", "deployment", "service_allocation", "deployment_job"):
            self.db.execute(f"DELETE FROM {table} WHERE tenant=?", (ident,))
        self.db.execute("DELETE FROM tenant WHERE id=?", (ident,))
        self.db.commit()

    def add_domain(self, ident: str, hostname: str) -> dict[str, Any]:
        tenant = self.get_tenant(ident)
        host = validate_hostname(hostname)
        if self._row("SELECT 1 FROM tenant_domain WHERE hostname=?", (host,)):
            raise APIError("conflict", "hostname already registered", details={"field": "hostname"})
        row = {
            "tenant": tenant["id"], "hostname": host,
            "kind": "custom", "is_primary": 0,
            "verification_token": uuid.uuid4().hex,
            "verification_status": "pending", "tls_status": "none",
            "mail_enabled": 0, "last_checked": None,
        }
        self.db.execute("""INSERT INTO tenant_domain
            (tenant, hostname, kind, is_primary, verification_token, verification_status, tls_status, mail_enabled, last_checked)
            VALUES (:tenant, :hostname, :kind, :is_primary, :verification_token, :verification_status, :tls_status, :mail_enabled, :last_checked)""", row)
        self.db.commit()
        return row

    def verify_domain(self, ident: str, hostname: str, *, verified: bool = True) -> dict[str, Any]:
        tenant = self.get_tenant(ident)
        host = validate_hostname(hostname)
        row = self._row("SELECT * FROM tenant_domain WHERE tenant=? AND hostname=?", (tenant["id"], host))
        if not row:
            raise APIError("not_found", f"domain {host} not found")
        status = "verified" if verified else "failed"
        self.db.execute("UPDATE tenant_domain SET verification_status=?, last_checked=? WHERE tenant=? AND hostname=?",
                        (status, time.time(), tenant["id"], host))
        self.db.commit()
        return self._row("SELECT * FROM tenant_domain WHERE tenant=? AND hostname=?", (tenant["id"], host))

    def set_primary_domain(self, ident: str, hostname: str) -> dict[str, Any]:
        tenant = self.get_tenant(ident)
        host = validate_hostname(hostname)
        row = self._row("SELECT * FROM tenant_domain WHERE tenant=? AND hostname=?", (tenant["id"], host))
        if not row:
            raise APIError("not_found", f"domain {host} not found")
        self.db.execute("UPDATE tenant_domain SET is_primary=0 WHERE tenant=?", (tenant["id"],))
        self.db.execute("UPDATE tenant_domain SET is_primary=1 WHERE tenant=? AND hostname=?", (tenant["id"], host))
        self.db.commit()
        return self._row("SELECT * FROM tenant_domain WHERE tenant=? AND hostname=?", (tenant["id"], host))

    def delete_domain(self, ident: str, hostname: str) -> None:
        tenant = self.get_tenant(ident)
        host = validate_hostname(hostname)
        cur = self.db.execute("DELETE FROM tenant_domain WHERE tenant=? AND hostname=?", (tenant["id"], host))
        self.db.commit()
        if not cur.rowcount:
            raise APIError("not_found", f"domain {host} not found")

    def dns_records(self, ident: str, hostname: str) -> dict[str, Any]:
        tenant = self.get_tenant(ident)
        host = validate_hostname(hostname)
        row = self._row("SELECT * FROM tenant_domain WHERE tenant=? AND hostname=?", (tenant["id"], host))
        if not row:
            raise APIError("not_found", f"domain {host} not found")
        return {
            "hostname": host,
            "records": [
                {"type": "TXT", "name": f"_ho-verify.{host}", "value": f"ho-verify={row['verification_token']}"},
                {"type": "CNAME", "name": host, "value": f"t-{tenant['tenant_id'][2:]}.suite.internal"},
            ],
        }

    def create_job(self, tenant: str, kind: str) -> dict[str, Any]:
        row = {"id": "job_" + uuid.uuid4().hex[:12], "tenant": tenant, "kind": kind,
               "status": "running", "created_at": time.time(), "ended_at": None, "detail": ""}
        self.db.execute("INSERT INTO deployment_job (id, tenant, kind, status, created_at, ended_at, detail) VALUES (:id, :tenant, :kind, :status, :created_at, :ended_at, :detail)", row)
        self.db.commit()
        return row

    def finish_job(self, job_id: str, status: str, detail: str = "") -> dict[str, Any]:
        self.db.execute("UPDATE deployment_job SET status=?, ended_at=?, detail=? WHERE id=?",
                        (status, time.time(), detail, job_id))
        self.db.commit()
        return self.get_job(job_id)

    def get_job(self, job_id: str) -> dict[str, Any]:
        row = self._row("SELECT * FROM deployment_job WHERE id=?", (job_id,))
        if not row:
            raise APIError("not_found", f"job {job_id} not found")
        row["steps"] = self._rows("SELECT * FROM deployment_job_step WHERE job=? ORDER BY started_at, rowid", (job_id,))
        return row

    def record_step(self, **fields: Any) -> None:
        self.db.execute("""INSERT INTO deployment_job_step
            (job, name, phase, status, started_at, ended_at, detail, data_json)
            VALUES (:job, :name, :phase, :status, :started_at, :ended_at, :detail, :data_json)""", fields)
        self.db.commit()

    def upsert_deployment(self, tenant: str, cell: str, site_name: str, status: str, release: str) -> None:
        self.db.execute("DELETE FROM deployment WHERE tenant=?", (tenant,))
        self.db.execute("""INSERT INTO deployment (tenant, cell, site_name, database_name, status, release_version)
            VALUES (?,?,?,?,?,?)""", (tenant, cell, site_name, site_name.replace(".", "_"), status, release))
        self.db.commit()

    def put_service_allocation(self, tenant: str, service: str, ref_id: str | None = None,
                               config: dict[str, Any] | None = None, secret_refs: list[str] | None = None) -> None:
        self.db.execute("""INSERT INTO service_allocation (tenant, service, ref_id, config, secret_refs)
            VALUES (?,?,?,?,?) ON CONFLICT(tenant, service) DO UPDATE SET
            ref_id=excluded.ref_id, config=excluded.config, secret_refs=excluded.secret_refs""",
            (tenant, service, ref_id, json.dumps(config or {}), json.dumps(secret_refs or [])))
        self.db.commit()
