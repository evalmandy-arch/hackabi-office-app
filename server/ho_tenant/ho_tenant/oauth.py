"""OIDC userinfo claims for the suite's own OAuth provider.

Frappe's ``openid_profile`` returns no ``email_verified`` claim and its ``sub``
comes from "User Social Login", which is null for users who never linked a
social login. Downstream apps need a stable subject and an explicit
verification claim, so this app overrides the whitelisted method through
Frappe's documented ``override_whitelisted_methods`` hook - no core patch.

Rules:

- ``sub`` is the Frappe user name (stable across email changes).
- ``email_verified`` is true only for an enabled user of this site; a disabled
  account gets an explicit false, never a missing claim that could be read as
  verified by a lenient client.
"""

from __future__ import annotations

import frappe


def openid_profile(*args, **kwargs):
    # Run Frappe's own implementation first (token validation, scopes, error
    # responses), then add the two claims it does not provide.
    from frappe.integrations.oauth2 import openid_profile as core_openid_profile

    core_openid_profile(*args, **kwargs)
    response = frappe.local.response
    if not isinstance(response, dict):
        return
    email = response.get("email")
    user = frappe.db.get_value("User", email, ["name", "enabled"], as_dict=True) if email else None
    if not user:
        return
    response["sub"] = user.name
    response["email_verified"] = bool(user.enabled)
