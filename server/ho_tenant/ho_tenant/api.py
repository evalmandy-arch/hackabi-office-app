"""Tenant runtime config endpoints (T0.3).

  public_config  (guest)  branding, enabled apps, app URLs, domains, version
  private_config (auth)   the above plus plan, quotas, flags, release channel
  apply_config   (signed)  the cell agent pushes a new config; stale versions
                          are rejected

No hostname is hardcoded: domains come from the request site's config.
"""

from __future__ import annotations

import json

import frappe
from frappe.utils import now_datetime

from ho_tenant.config import (
    etag,
    is_fresh,
    private_payload,
    public_payload,
    verify_signature,
)

SETTINGS_DOCTYPE = "HO Tenant Settings"
CACHE_KEY = "ho_tenant:public_config"
CACHE_SECONDS = 60


def _settings() -> dict:
    doc = frappe.get_cached_doc(SETTINGS_DOCTYPE)
    return {field.fieldname: doc.get(field.fieldname) for field in doc.meta.fields}


def _headers(tag: str) -> None:
    headers = {"ETag": tag, "Cache-Control": f"private, max-age={CACHE_SECONDS}"}
    response = getattr(frappe.local, "response", None)
    if isinstance(response, dict):
        response.setdefault("headers", {}).update(headers)


@frappe.whitelist(allow_guest=True)
def public_config():
    """Guest: only PUBLIC_FIELDS. Cached 60 s, ETag from config_version."""
    cached = frappe.cache().get_value(CACHE_KEY)
    if cached:
        payload = json.loads(cached)
    else:
        payload = public_payload(_settings())
        frappe.cache().set_value(CACHE_KEY, json.dumps(payload), expires_in_sec=CACHE_SECONDS)
    _headers(etag(payload))
    return payload


@frappe.whitelist()
def private_config():
    """Authenticated: the public payload plus admin-only fields."""
    if frappe.session.user == "Guest":
        frappe.throw("Not permitted", frappe.PermissionError)
    payload = private_payload(_settings())
    _headers(etag(payload))
    return payload


@frappe.whitelist(allow_guest=True, methods=["POST"])
def apply_config():
    """Signed push from the cell agent. Rejects stale config_version."""
    body = frappe.request.get_data()
    signature = frappe.get_request_header("X-HO-Signature") or ""
    secret = frappe.conf.get("ho_tenant_agent_secret") or ""
    if not verify_signature(body, signature, secret):
        frappe.throw("Invalid signature", frappe.PermissionError)

    incoming = json.loads(body or b"{}")
    doc = frappe.get_doc(SETTINGS_DOCTYPE)
    if not is_fresh(incoming.get("config_version"), doc.config_version):
        frappe.throw(
            f"Stale config_version {incoming.get('config_version')} <= {doc.config_version}",
            frappe.ValidationError,
        )
    for field, value in incoming.items():
        if doc.meta.has_field(field):
            doc.set(field, json.dumps(value) if isinstance(value, (dict, list)) else value)
    doc.synced_at = now_datetime()
    doc.save(ignore_permissions=True)
    frappe.cache().delete_value(CACHE_KEY)
    return {"ok": True, "config_version": doc.config_version}
