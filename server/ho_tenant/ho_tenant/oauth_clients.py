"""Per-site OAuth client provisioning (T0.5).

OAuth clients belong to one tenant's site database, never to the bench-wide
config. This module generates the client for the site's own domains and
reports any OAuth settings still found in the common (bench-wide) config so
adoption can remove them.
"""

from __future__ import annotations

from urllib.parse import urlparse

import frappe

from ho_tenant.oauth import allowed_redirect_uris

CLIENT_APP_NAME = "Home Office"
# Keys that must not describe a login client at bench level.
COMMON_OAUTH_KEYS = (
    "oauth_client_id",
    "oauth_client_secret",
    "oauth_redirect_uri",
    "google_oauth_client_id",
    "google_oauth_client_secret",
)
DEFAULT_CALLBACK_PATH = "/api/method/frappe.integrations.oauth2.app_authorize"


def tenant_domains() -> list[str]:
    """This site's hostname plus every configured tenant domain.

    The same rule as the suite's tenant context, kept here so ho_tenant does not
    depend on the suite app.
    """
    current = urlparse(frappe.utils.get_url()).hostname
    hosts = {current.lower()} if current else set()
    for key in ("tenant_domains", "suite_tenant_domains"):
        raw = frappe.conf.get(key) or ""
        items = [item.strip().lower().lstrip(".") for item in str(raw).replace(",", " ").split()]
        hosts.update(item for item in items if item and "/" not in item)
    return sorted(hosts)


def redirect_uris(callback_path: str = DEFAULT_CALLBACK_PATH) -> list[str]:
    """Every tenant domain's callback, with non-web schemes filtered."""
    scheme = urlparse(frappe.utils.get_url()).scheme or "https"
    path = "/" + callback_path.lstrip("/")
    return allowed_redirect_uris([f"{scheme}://{host}{path}" for host in tenant_domains()])


def ensure_oauth_client(callback_path: str = DEFAULT_CALLBACK_PATH) -> str:
    """Create or update this site's OAuth client; returns its name."""
    uris = redirect_uris(callback_path)
    if not uris:
        frappe.throw("This tenant has no domain to register", frappe.ValidationError)
    existing = frappe.db.get_value("OAuth Client", {"app_name": CLIENT_APP_NAME}, "name")
    if existing:
        client = frappe.get_doc("OAuth Client", existing)
    else:
        client = frappe.get_doc(
            {
                "doctype": "OAuth Client",
                "app_name": CLIENT_APP_NAME,
                "scopes": "openid profile email",
                "grant_type": "Authorization Code",
                "response_type": "Code",
                "skip_authorization": 0,
            }
        )
    client.redirect_uris = "\n".join(uris)
    client.default_redirect_uri = uris[0]
    if existing:
        client.save(ignore_permissions=True)
    else:
        client.insert(ignore_permissions=True)
    return client.name


def common_config_oauth_keys(common_config: dict) -> list[str]:
    """OAuth keys that must not be bench-wide (adoption removes these)."""
    return sorted(key for key in COMMON_OAUTH_KEYS if common_config.get(key))
