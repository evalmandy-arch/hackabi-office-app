"""Pure tenant-config logic (T0.3).

No Frappe imports: everything here is a function of plain values, so the
guest-endpoint leak test and the version/signature rules run as unit tests
without a bench. `api.py` is the thin Frappe wrapper around these.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any, Mapping

# Fields a guest may see. Anything not listed here must never leave the site.
PUBLIC_FIELDS = (
    "tenant_name",
    "primary_domain",
    "enabled_apps",
    "branding",
    "app_urls",
    "native_app_hosts",
    "tenant_domains",
    "config_version",
)

# Fields only an authenticated admin may see.
PRIVATE_FIELDS = (
    "tenant_id",
    "plan",
    "feature_flags",
    "quotas",
    "release_channel",
    "synced_at",
)


def parse_json(value: Any, default: Any) -> Any:
    """Accept a JSON string (DocType Code field), a dict/list or None."""
    if value in (None, ""):
        return default
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return default
    return value


def _as_list(value: Any) -> list[str]:
    parsed = parse_json(value, [])
    if isinstance(parsed, str):
        parsed = [item.strip() for item in parsed.replace(",", " ").split()]
    return [str(item) for item in parsed if str(item).strip()]


def public_payload(settings: Mapping[str, Any]) -> dict[str, Any]:
    """Exactly PUBLIC_FIELDS, never a private value (guest endpoint)."""
    return {
        "tenant_name": settings.get("tenant_name") or "",
        "primary_domain": settings.get("primary_domain") or "",
        "enabled_apps": _as_list(settings.get("enabled_apps")),
        "branding": parse_json(settings.get("branding"), {}),
        "app_urls": parse_json(settings.get("app_urls"), {}),
        "native_app_hosts": _as_list(settings.get("native_app_hosts")),
        "tenant_domains": _as_list(settings.get("tenant_domains")),
        "config_version": int(settings.get("config_version") or 0),
    }


def private_payload(settings: Mapping[str, Any]) -> dict[str, Any]:
    """The public payload plus the authenticated-only fields."""
    payload = public_payload(settings)
    payload.update(
        {
            "tenant_id": settings.get("tenant_id") or "",
            "plan": settings.get("plan") or "",
            "feature_flags": parse_json(settings.get("feature_flags"), {}),
            "quotas": parse_json(settings.get("quotas"), {}),
            "release_channel": settings.get("release_channel") or "",
            "synced_at": str(settings.get("synced_at") or ""),
        }
    )
    return payload


def is_fresh(incoming: Any, current: Any) -> bool:
    """apply_config only moves forward: a stale version is rejected."""
    try:
        return int(incoming) > int(current or 0)
    except (TypeError, ValueError):
        return False


def sign(body: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def verify_signature(body: bytes, signature: str, secret: str) -> bool:
    if not signature or not secret:
        return False
    return hmac.compare_digest(sign(body, secret), signature.strip().lower())


def etag(settings: Mapping[str, Any]) -> str:
    """Strong ETag derived from the config version, not from a clock."""
    return f'"{int(settings.get("config_version") or 0)}"'
