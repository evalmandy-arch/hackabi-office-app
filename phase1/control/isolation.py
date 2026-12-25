"""T3.x isolation, quotas and tenant #0 adoption."""
from __future__ import annotations

import json
import re
from typing import Any

from .registry import APIError, Registry

SITE_OWNER_RE = re.compile(r"^(t_[a-z0-9]{12})\.internal$")


class QuotaEnforcer:
    """Enforces plan quotas from the registry; mail quota is always 0 (out of launch scope)."""

    def __init__(self, registry: Registry) -> None:
        self.registry = registry

    def check(self, tenant_id: str, resource: str, requested: int = 1) -> dict[str, Any]:
        row = self.registry._row("SELECT plan FROM tenant WHERE id=?", (tenant_id,))
        if not row:
            raise APIError("not_found", f"tenant {tenant_id} not found")
        plan = json.loads(self.registry._row("SELECT quotas FROM plan WHERE name=?", (row["plan"],))["quotas"])
        limit = int(plan.get(resource, 0))
        usage = sum(
            json.loads(r["config"]).get(resource, 0)
            for r in self.registry._rows("SELECT config FROM service_allocation WHERE tenant=?", (tenant_id,))
        )
        if resource == "mail" or usage + requested > limit:
            raise APIError("forbidden", f"quota exceeded: {resource} limit {limit}, usage {usage}",
                           details={"resource": resource, "limit": limit, "usage": usage})
        return {"resource": resource, "limit": limit, "usage": usage, "requested": requested}


class TenantIsolator:
    """Refuses any cell operation that crosses tenant boundaries."""

    def __init__(self, agent: Any, registry: Registry | None = None) -> None:
        self.agent = agent
        self.registry = registry

    def call(self, env: Any) -> Any:
        site = (env.params or {}).get("site_name", "")
        m = SITE_OWNER_RE.match(site)
        owner = m.group(1) if m else None
        if owner is None and self.registry is not None:
            row = self.registry._row("SELECT tenant FROM deployment WHERE site_name=?", (site,))
            owner = row.get("tenant") if row else None
        if site and owner != env.tenant_id:
            raise APIError("forbidden", f"site {site} does not belong to {env.tenant_id}")
        if (env.params or {}).get("tenant_id") and env.params["tenant_id"] != env.tenant_id:
            raise APIError("forbidden", "cross-tenant parameter")
        return self.agent.call(env)

    @staticmethod
    def collab_path(tenant_id: str) -> str:
        return f"tenants/{tenant_id}/collab/"
