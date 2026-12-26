"""Domains, TLS and routing (T2.1 / T2.2) with header-spoofing protection."""
from __future__ import annotations

import hashlib
import secrets
import time
from typing import Any, Callable

from .registry import APIError, Registry

# Headers that must never be trusted to select a tenant.
SPOOFABLE_HEADERS = ("x-frappe-site-name", "x-forwarded-host", "x-original-host", "x-tenant-id")


class DomainRouter:
    """Resolves a request host to a tenant using only verified registry domains.

    The HTTP headers listed in SPOOFABLE_HEADERS are deliberately ignored:
    a client cannot switch tenants by setting a header or forging Host.
    """

    def __init__(self, registry: Registry, agent: Any = None) -> None:
        self.registry = registry
        self.agent = agent

    def resolve(self, host: str, headers: dict[str, str] | None = None) -> dict[str, Any]:
        host = (host or "").split(":")[0].strip().lower().rstrip(".")
        row = self.registry._row(
            "SELECT * FROM tenant_domain WHERE hostname=? AND verification_status='verified' AND is_primary=1",
            (host,),
        )
        if not row:
            raise APIError("not_found", f"no verified primary domain for {host}")
        return {"tenant": row["tenant"], "hostname": row["hostname"], "tls_status": row["tls_status"],
                "upstream": f"{row['tenant']}.internal"}

    def upsert_route(self, host: str, headers: dict[str, str] | None = None) -> dict[str, Any]:
        resolved = self.resolve(host, headers)
        if self.agent is not None:
            self.agent.call(_op("routing.upsert", resolved["tenant"],
                                {"hostname": resolved["hostname"], "upstream": resolved["upstream"]}))
        return resolved


class DomainVerifier:
    """TXT-based domain ownership verification and ACME HTTP-01 TLS issuance (T2.1/T2.2)."""

    def __init__(self, registry: Registry, dns_lookup: Callable[[str], list[str]] | None = None) -> None:
        self.registry = registry
        self.dns_lookup = dns_lookup or self._dig_txt
        self.challenges: dict[str, tuple[str, float]] = {}

    @staticmethod
    def _dig_txt(name: str) -> list[str]:
        import shutil
        import subprocess
        if not shutil.which("dig"):
            return []
        out = subprocess.run(["dig", "+short", "TXT", name], capture_output=True, text=True, timeout=10)
        return [line.strip().strip('"') for line in out.stdout.splitlines() if line.strip()]

    def verify(self, tenant_id: str, hostname: str) -> dict[str, Any]:
        dom = self.registry._row("SELECT * FROM tenant_domain WHERE tenant=? AND hostname=?",
                                 (tenant_id, hostname))
        if not dom:
            raise APIError("not_found", f"domain {hostname} not found")
        expected = f"ho-verify={dom['verification_token']}"
        records = self.dns_lookup(f"_ho-verify.{hostname}")
        ok = expected in records
        return self.registry.verify_domain(tenant_id, hostname, verified=ok)

    def http01_challenge(self, hostname: str) -> dict[str, str]:
        dom = self.registry._row("SELECT * FROM tenant_domain WHERE hostname=? AND verification_status='verified'",
                                 (hostname,))
        if not dom:
            raise APIError("not_found", f"verified domain {hostname} not found")
        token = secrets.token_urlsafe(24)
        thumbprint = hashlib.sha256(dom["verification_token"].encode()).hexdigest()[:32]
        self.challenges[hostname] = (token, time.time())
        return {"url": f"http://{hostname}/.well-known/acme-challenge/{token}",
                "value": f"{token}.{thumbprint}"}

    def issue_tls(self, hostname: str, *, acme_ok: bool = True) -> dict[str, Any]:
        dom = self.registry._row("SELECT * FROM tenant_domain WHERE hostname=? AND verification_status='verified'",
                                 (hostname,))
        if not dom:
            raise APIError("not_found", f"verified domain {hostname} not found")
        if hostname not in self.challenges:
            raise APIError("validation_error", "HTTP-01 challenge not started")
        status = "issued" if acme_ok else "failed"
        self.registry.db.execute("UPDATE tenant_domain SET tls_status=? WHERE hostname=?", (status, hostname))
        self.registry.db.commit()
        self.challenges.pop(hostname, None)
        return self.registry._row("SELECT * FROM tenant_domain WHERE hostname=?", (hostname,))


def _op(operation: str, tenant_id: str, params: dict[str, Any]) -> Any:
    from phase1.orchestrator.steps import _Envelope

    return _Envelope(
        request_id=secrets.token_hex(8),
        tenant_id=tenant_id,
        operation=operation,
        params=params,
        issued_at=int(time.time()),
        idempotency_key=f"domain:{tenant_id}:{operation}:{hashlib.sha256(repr(params).encode()).hexdigest()[:12]}",
    )
