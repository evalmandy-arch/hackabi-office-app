"""Tenant-scoped collaboration grants (T0.4).

The suite is the only issuer. A grant is a short-lived EdDSA JWT that names one
document and one mode; the collaboration relay verifies it and never decides
access on its own.

Claims: ``tid`` (tenant), ``site``, ``sub`` (user), ``doc``
(``<doctype>:<name>``), ``mode`` (``read``/``write``), ``jti``, ``iat``, ``exp``,
``kid``.

Signing keys are per tenant and live in the site's config for now
(``collab_signing_keys`` = ``{kid: base64 pkcs8 DER}``, ``collab_signing_kid`` =
the key to sign with). SecretStore replaces this in T1.2. Two keys stay
configured during rotation; the relay resolves by ``kid``.
"""

from __future__ import annotations

import base64
import json
import secrets
import time

import frappe
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

GRANT_TTL_SECONDS = 90
GRANT_MIN_SECONDS = 60
GRANT_MAX_SECONDS = 120
SIGNING_KEYS_CONFIG = "collab_signing_keys"
SIGNING_KID_CONFIG = "collab_signing_kid"
MODES = ("read", "write")


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def tenant_id() -> str:
    """The tenant this site belongs to (site config, else the tenant settings)."""
    value = frappe.conf.get("tenant_id") or frappe.db.get_single_value("HO Tenant Settings", "tenant_id")
    if not value:
        frappe.throw("This site has no tenant id", frappe.ValidationError)
    return str(value)


def _keys() -> dict[str, str]:
    raw = frappe.conf.get(SIGNING_KEYS_CONFIG) or {}
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = {}
    if not isinstance(raw, dict) or not raw:
        frappe.throw("No collaboration signing key is configured", frappe.ValidationError)
    return {str(kid): str(value) for kid, value in raw.items()}


def _signing_kid(keys: dict[str, str]) -> str:
    kid = frappe.conf.get(SIGNING_KID_CONFIG)
    if kid and kid in keys:
        return str(kid)
    return next(iter(keys))


def _private_key(kid: str) -> Ed25519PrivateKey:
    value = _keys()[kid]
    return serialization.load_der_private_key(base64.urlsafe_b64decode(value + "=="), password=None)


def _public_b64(kid: str) -> str:
    public = _private_key(kid).public_key()
    return _b64url(
        public.public_bytes(
            encoding=serialization.Encoding.DER,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )


@frappe.whitelist()
def public_keys() -> dict:
    """The public half of this tenant's keys, for the relay's KeyResolver."""
    tid = tenant_id()
    return {tid: {kid: _public_b64(kid) for kid in _keys()}}


@frappe.whitelist()
def issue_grant(doctype: str, name: str, mode: str) -> str:
    """Sign a grant for one document after checking Frappe permissions."""
    if mode not in MODES:
        frappe.throw("mode must be read or write", frappe.ValidationError)
    if frappe.session.user in (None, "", "Guest"):
        frappe.throw("Not permitted", frappe.PermissionError)
    document = frappe.get_doc(doctype, name)
    # Frappe owns the permission decision; the relay only enforces the result.
    document.check_permission("read" if mode == "read" else "write")

    keys = _keys()
    kid = _signing_kid(keys)
    now = int(time.time())
    tid = tenant_id()
    site = frappe.utils.get_url()
    user = frappe.session.user
    # The native relay binary was spawned with an audience and a role by the
    # old relay-side minting (see docs/COLLAB-BINARY-CONTRACT.md), so the suite
    # grant carries them too: aud names the room, role the engine's authority.
    prefix = frappe.conf.get("collab_prefix") or "/collab"
    claims = {
        "tid": tid,
        "site": site,
        "sub": user,
        "name": frappe.db.get_value("User", user, "full_name") or user,
        "doc": f"{doctype}:{name}",
        "mode": mode,
        "role": "editor" if mode == "write" else "viewer",
        "aud": f"{site}{prefix}/rooms/{tid}:{doctype}:{name}",
        "jti": secrets.token_urlsafe(16),
        "iat": now,
        "exp": now + GRANT_TTL_SECONDS,
        "kid": kid,
    }
    header = {"alg": "EdDSA", "typ": "JWT", "kid": kid}
    signed = f"{_b64url(json.dumps(header, separators=(',', ':')).encode())}.{_b64url(json.dumps(claims, separators=(',', ':')).encode())}"
    signature = _private_key(kid).sign(signed.encode())
    return f"{signed}.{_b64url(signature)}"
