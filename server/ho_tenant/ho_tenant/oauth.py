"""OIDC userinfo claims for the suite's own OAuth provider.

Frappe's ``openid_profile`` returns no ``email_verified`` claim and its ``sub``
comes from "User Social Login", which is null for users who never linked a
social login. Downstream apps need a stable subject and an explicit
verification claim, so this app overrides the whitelisted method through
Frappe's documented ``override_whitelisted_methods`` hook - no core patch.

Rules:

- ``sub`` is the Frappe user name (stable across email changes).
- ``email_verified`` is true only for an enabled user who is either
  admin-created (a Desk/System User) or has completed the emailed sign-up
  verification (a Website User with no pending ``reset_password_key``).
  Everyone else gets an explicit false, never a missing claim that a lenient
  client could read as verified.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

import frappe

from ho_tenant.secrets import secret_source

STATE_TTL_SECONDS = 600
STATE_SECRET_NAME = "oauth_state_secret"


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _state_secret() -> str:
    value = secret_source().get(STATE_SECRET_NAME)
    if not value:
        frappe.throw("OAuth state secret is not configured", frappe.ValidationError)
    return value


def oauth_state(domain: str, nonce: str | None = None, now: int | None = None) -> str:
    """Signed state that names the domain the OAuth flow started on.

    A flow started on tenant A carries A in the state; it cannot be completed
    on tenant B even if B receives the callback with A's code.
    """
    issued = int(time.time()) if now is None else int(now)
    payload = {
        "domain": domain,
        "nonce": nonce or secrets.token_urlsafe(12),
        "iat": issued,
        "exp": issued + STATE_TTL_SECONDS,
    }
    body = _b64url(json.dumps(payload, separators=(",", ":")).encode())
    signature = hmac.new(_state_secret().encode(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{signature}"


def verify_oauth_state(state: str, expected_domain: str, now: int | None = None) -> bool:
    """True only for an unexpired state signed for ``expected_domain``."""
    try:
        body, signature = (state or "").split(".", 1)
        expected = hmac.new(_state_secret().encode(), body.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            return False
        payload = json.loads(base64.urlsafe_b64decode(body + "=="))
    except (ValueError, KeyError):
        return False
    current = int(time.time()) if now is None else int(now)
    return (
        payload.get("domain") == expected_domain
        and int(payload.get("exp", 0)) >= current
        and int(payload.get("iat", 0)) <= current
    )


RAVEN_REDIRECT_FLAG = "allow_raven_redirect"
# The foreign Raven deep-link scheme this module filters out by default.
RAVEN_SCHEME = "raven.thecommit.company"  # ho-host-allow: the scheme being filtered


def raven_redirect_allowed() -> bool:
    """The foreign Raven mobile redirect is off unless the site opts in."""
    return bool(frappe.conf.get(RAVEN_REDIRECT_FLAG))


def allowed_redirect_uris(uris: list[str]) -> list[str]:
    """Keep http(s) redirects; keep the Raven scheme only with the flag.

    OAuth clients live in each site's database (T0.5), and a custom scheme
    redirect is a mobile deep link, not a web origin: it is opt-in.
    """
    allowed = []
    for uri in uris:
        scheme = str(uri).split(":", 1)[0].lower() if ":" in str(uri) else ""
        if scheme in ("http", "https") or (scheme == RAVEN_SCHEME and raven_redirect_allowed()):
            allowed.append(uri)
    return allowed


@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])
def openid_profile(*args, **kwargs):
    # Run Frappe's own implementation first (token validation, scopes, error
    # responses), then add the two claims it does not provide.
    from frappe.integrations.oauth2 import openid_profile as core_openid_profile

    core_openid_profile(*args, **kwargs)
    response = frappe.local.response
    if not isinstance(response, dict):
        return
    email = response.get("email")
    user = (
        frappe.db.get_value(
            "User",
            {"email": email},
            ["name", "enabled", "user_type", "reset_password_key"],
            as_dict=True,
        )
        if email
        else None
    )
    if not user:
        return
    response["sub"] = user.name
    # A pending reset key means the emailed verification was never completed.
    verified = bool(user.enabled) and (
        user.user_type == "System User" or not user.reset_password_key
    )
    response["email_verified"] = verified
