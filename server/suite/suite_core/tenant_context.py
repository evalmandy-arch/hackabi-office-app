"""Tenant context helpers (T0.2).

No production hostname is hardcoded here. The site's own URL comes from
``frappe.utils.get_url()`` and every additional domain comes from per-site
configuration (which becomes a Tenant Domain record in T1.8). These helpers
feed the SPA's ``window.__HO_RUNTIME__`` boot payload and any origin checks.
"""

from __future__ import annotations

import json
from urllib.parse import urlparse

import frappe
from frappe.utils import get_url


def _hosts(value: object) -> set[str]:
    if isinstance(value, str):
        items = [item.strip() for item in value.replace(",", " ").split()]
    elif isinstance(value, (list, tuple)):
        items = [str(item).strip() for item in value]
    else:
        items = []
    return {item.lower().lstrip(".") for item in items if item and "/" not in item}


def tenant_domains() -> list[str]:
    """All hostnames this tenant is served on, derived from the request site."""
    hosts = set()
    current = urlparse(get_url()).hostname
    if current:
        hosts.add(current.lower())
    for key in ("tenant_domains", "suite_tenant_domains"):
        hosts.update(_hosts(frappe.conf.get(key)))
    return sorted(hosts)


def primary_domain() -> str:
    configured = frappe.conf.get("suite_primary_domain")
    if configured:
        return str(configured).lower()
    return urlparse(get_url()).hostname or ""


def allowed_origins() -> list[str]:
    """Origin allowlist for the tenant's domains (used by edge/CORS checks)."""
    return [f"https://{host}" for host in tenant_domains()]


def oauth_redirect_uris(callback_path: str) -> list[str]:
    """Redirect URIs for every domain this tenant is served on (T0.5).

    An OAuth client belongs to a tenant, not to one host: when a domain is
    added or made primary, its callback is already registered and no code or
    config change is needed. ``callback_path`` is the client's callback route
    (for example ``/auth/oauth/callback``).
    """
    scheme = urlparse(get_url()).scheme or "https"
    path = "/" + callback_path.lstrip("/")
    return [f"{scheme}://{host}{path}" for host in tenant_domains()]


def runtime_config_json() -> str:
    """JSON for window.__HO_RUNTIME__, injected by the suite shell at boot."""
    # Neutral key: `booking`. The old key remains readable for existing sites
    # until adoption (T1.8) migrates it; it is never written back.
    booking_url = frappe.conf.get("suite_booking_url") or frappe.conf.get("suite_tymeslot_url") or ""
    native_hosts = _hosts(frappe.conf.get("suite_native_app_hosts"))
    return json.dumps(
        {
            "appUrls": {"booking": booking_url},
            "nativeAppHosts": sorted(native_hosts),
            "tenantDomains": tenant_domains(),
            "primaryDomain": primary_domain(),
        }
    )
