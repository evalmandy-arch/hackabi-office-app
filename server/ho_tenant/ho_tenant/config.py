"""Pure tenant-config logic (T0.3).

No Frappe imports: everything here is a function of plain values, so the
guest-endpoint leak test and the version/signature rules run as unit tests
without a bench. `api.py` is the thin Frappe wrapper around these.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
from typing import Any, Mapping
from urllib.parse import urlparse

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
    if isinstance(value, str):
        stripped = value.strip()
        # A JSON array, otherwise a comma/space separated list (DocType Data).
        parsed = parse_json(stripped, []) if stripped.startswith("[") else stripped.replace(",", " ").split()
    else:
        parsed = parse_json(value, [])
    return [str(item).strip() for item in parsed if str(item).strip()]


def public_payload(settings: Mapping[str, Any]) -> dict[str, Any]:
    """Exactly PUBLIC_FIELDS, never a private value (guest endpoint)."""
    return {
        "tenant_name": settings.get("tenant_name") or "",
        "primary_domain": settings.get("primary_domain") or "",
        "enabled_apps": _as_list(settings.get("enabled_apps")),
        # Public endpoints only ever carry public URLs and hostnames.
        "branding": public_branding(settings.get("branding")),
        "app_urls": public_urls(settings.get("app_urls")),
        "native_app_hosts": [host for host in _as_list(settings.get("native_app_hosts")) if is_public_host(host)],
        "tenant_domains": [host for host in _as_list(settings.get("tenant_domains")) if is_public_host(host)],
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


def if_none_match(matches: str, current: str) -> bool:
    """True when the client's If-None-Match covers the current ETag (-> 304)."""
    if not matches:
        return False
    candidates = {item.strip() for item in matches.split(",")}
    return current in candidates or "*" in candidates


# --- hardening: validation of everything apply_config accepts ---------------

MAX_TEXT = 200
TEXT_FIELDS = (
    "tenant_name",
    "primary_domain",
    "tenant_domains",
    "native_app_hosts",
    "release_channel",
    "tenant_id",
)
COLOUR_KEYS = {"primary", "accent", "background", "text", "surface"}
URL_KEYS = {"logo", "favicon", "logo_url", "favicon_url"}
BRANDING_KEYS = COLOUR_KEYS | URL_KEYS | {"product_name"}
COLOUR_RE = re.compile(r"^(#[0-9a-fA-F]{3,8}|(?:rgb|hsl)a?\(\s*[\d.%,\s/]+\))$")
APP_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{0,30}$")
INTERNAL_NAMES = {
    "backend", "frontend", "db", "redis-cache", "redis-queue", "websocket",
    "suite-ai-1", "suite-mail", "opendoc-share", "suite-sfu", "office-backend",
    "office-frontend", "office-websocket", "office-signudoc", "office-tymeslot-1",
}
INTERNAL_HOST_RE = re.compile(
    r"^(?:[a-z0-9-]+\.)*internal$"
    r"|^(?:127\.|10\.|0\.0\.0\.0|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.)"
    r"|^\[?::1\]?$"
)


LOCALHOST_SUFFIXES = (".localhost", ".local", ".localdomain", ".internal", ".home.arpa")  # ho-host-allow: rejected-localhost list
IPV4_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")


def is_public_url(value: str) -> bool:
    """Same-origin path, or an https URL that is not an internal service."""
    if not isinstance(value, str) or not value or len(value) > 500:
        return False
    if any(ord(char) < 32 for char in value):
        return False
    if value.startswith("/") and not value.startswith("//"):
        return True
    parsed = urlparse(value)
    if parsed.scheme != "https":
        return False
    # Embedded credentials are never acceptable. ho-host-allow: detects "user" hostname as a rejection example
    if parsed.username or parsed.password or "@" in parsed.netloc:
        return False
    raw_host = parsed.netloc.rsplit("@", 1)[-1]
    # IPv6 literals arrive bracketed ([::1], [fd00::1]), possibly with a port.
    if raw_host.startswith("["):
        return False
    host = (parsed.hostname or "").lower()
    if not host or ":" in host:  # any IPv6 literal
        return False
    if IPV4_RE.match(host) or host == "localhost" or host.endswith(LOCALHOST_SUFFIXES):  # ho-host-allow: checks localhost variants
        return False
    if "." not in host:
        return False
    return host not in INTERNAL_NAMES and not INTERNAL_HOST_RE.search(host)


def _valid_text(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) <= MAX_TEXT
        and not any(ord(char) < 32 for char in value)
    )


def validate_config(payload: Mapping[str, Any]) -> list[str]:
    """Return every reason the payload must be rejected (empty = valid)."""
    errors: list[str] = []
    for field in TEXT_FIELDS:
        if field in payload and payload[field] is not None and not _valid_text(payload[field]):
            errors.append(f"{field}: must be text <= {MAX_TEXT} chars without control characters")

    branding = payload.get("branding", {})
    if not isinstance(branding, dict):
        errors.append("branding: must be an object")
    else:
        for key, value in branding.items():
            if key not in BRANDING_KEYS:
                errors.append(f"branding.{key}: unsupported key")
            elif key == "product_name":
                if not _valid_text(value) or len(value) > 60:
                    errors.append("branding.product_name: invalid")
            elif key in URL_KEYS:
                if not is_public_url(value):
                    errors.append(f"branding.{key}: must be a same-origin path or public https URL")
            elif not isinstance(value, str) or not COLOUR_RE.match(value):
                errors.append(f"branding.{key}: invalid colour")

    app_urls = payload.get("app_urls", {})
    if not isinstance(app_urls, dict):
        errors.append("app_urls: must be an object")
    else:
        for app_id, url in app_urls.items():
            if not APP_ID_RE.match(str(app_id)):
                errors.append(f"app_urls.{app_id}: invalid app id")
            elif not is_public_url(url):
                errors.append(f"app_urls.{app_id}: must be a same-origin path or public https URL")

    enabled = payload.get("enabled_apps")
    if enabled is not None:
        if not isinstance(enabled, list) or not all(APP_ID_RE.match(str(item)) for item in enabled):
            errors.append("enabled_apps: must be a list of app ids")
    return errors


def should_throttle(failures: int, limit: int) -> bool:
    """The limiter applies to rejected attempts only, never to a valid request."""
    try:
        return int(failures) >= int(limit)
    except (TypeError, ValueError):
        return False


def timestamp_is_fresh(timestamp: Any, now: int, window: int = 300) -> bool:
    """Signed payloads expire: reject a missing or out-of-window timestamp."""
    try:
        return abs(int(now) - int(timestamp)) <= window
    except (TypeError, ValueError):
        return False


def generate_agent_secret() -> str:
    """A random per-tenant secret, generated at provisioning (T1.8).

    It is stored in the SecretStore and only this site's value is written to
    that site's config; there is no shared master secret. The site verifies
    signatures with its own value directly.
    """
    return secrets.token_urlsafe(32)


def is_public_host(host: str) -> bool:
    host = (host or "").lower()
    return bool(host) and host not in INTERNAL_NAMES and not INTERNAL_HOST_RE.search(host)


def public_branding(values: Any) -> dict[str, str]:
    """Branding safe for a guest: known keys only, URL keys must be public."""
    parsed = parse_json(values, {})
    if not isinstance(parsed, dict):
        return {}
    result: dict[str, str] = {}
    for key, value in parsed.items():
        if key not in BRANDING_KEYS or not isinstance(value, str):
            continue
        if key in URL_KEYS:
            if is_public_url(value):
                result[key] = value
        elif key == "product_name":
            if _valid_text(value) and len(value) <= 60:
                result[key] = value
        elif COLOUR_RE.match(value):
            result[key] = value
    return result


def public_urls(values: Any) -> dict[str, str]:
    """Keep only public URLs: public_config must never expose an internal one."""
    parsed = parse_json(values, {})
    if not isinstance(parsed, dict):
        return {}
    return {str(key): value for key, value in parsed.items() if is_public_url(value)}
