"""Frappe OAuth/OIDC provider shims for the Suite's external apps.

Frappe's stock userinfo response derives `sub` from an old Social Login row
and never sends `email_verified`. Generic OIDC clients (SignuDoc, Tymeslot)
need a stable subject and an explicit verification claim, so the Suite
normalises them here without changing Frappe core.
"""

import frappe
from frappe.integrations.oauth2 import openid_profile as frappe_openid_profile


@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])
def openid_profile(*args, **kwargs):
	result = frappe_openid_profile(*args, **kwargs)
	body = frappe.local.response
	if isinstance(body, dict):
		body["sub"] = body.get("sub") or body.get("email")
		body["email_verified"] = True
	return result
