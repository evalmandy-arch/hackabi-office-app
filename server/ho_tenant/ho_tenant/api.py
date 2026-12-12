"""Tenant runtime config endpoints (T0.3).

  public_config  (guest)  branding, enabled apps, app URLs, domains, version
  private_config (auth)   the above plus plan, quotas, flags, release channel
  apply_config   (signed)  the cell agent pushes a new config; stale versions
                          are rejected

No hostname is hardcoded: domains come from the request site's config.
"""

from __future__ import annotations

import json
import time

import frappe
from frappe.utils import now_datetime

from ho_tenant.config import (
    etag,
    if_none_match,
    is_fresh,
    private_payload,
    public_payload,
    should_throttle,
    timestamp_is_fresh,
    validate_config,
    verify_signature,
)

SETTINGS_DOCTYPE = "HO Tenant Settings"
CACHE_SECONDS = 60
SIGNATURE_WINDOW_SECONDS = 300
APPLY_LIMIT_PER_MINUTE = 10


def _cache_key() -> str:
    # Frappe's cache is already namespaced per site; the site name is included
    # explicitly so a shared Redis can never serve one tenant's config to another.
    return f"ho_tenant:public_config:{frappe.local.site}"


def _settings() -> dict:
    doc = frappe.get_cached_doc(SETTINGS_DOCTYPE)
    return {field.fieldname: doc.get(field.fieldname) for field in doc.meta.fields}


def _headers(tag: str) -> None:
    # Frappe copies frappe.local.response_headers onto the final Response in
    # app.process_response(); writing to local.response["headers"] is ignored.
    headers = frappe.local.response_headers
    headers["ETag"] = tag
    headers["Cache-Control"] = f"private, max-age={CACHE_SECONDS}"


@frappe.whitelist(allow_guest=True)
def public_config():
    """Guest: only PUBLIC_FIELDS. Cached 60 s, ETag from config_version."""
    cached = frappe.cache().get_value(_cache_key())
    if cached:
        payload = json.loads(cached)
    else:
        payload = public_payload(_settings())
        frappe.cache().set_value(_cache_key(), json.dumps(payload), expires_in_sec=CACHE_SECONDS)
    tag = etag(payload)
    _headers(tag)
    if if_none_match(frappe.get_request_header("If-None-Match") or "", tag):
        frappe.local.response["http_status_code"] = 304
        return None
    return payload


@frappe.whitelist()
def private_config():
    """Authenticated: the public payload plus admin-only fields."""
    if frappe.session.user == "Guest":
        frappe.throw("Not permitted", frappe.PermissionError)
    payload = private_payload(_settings())
    _headers(etag(payload))
    return payload


def _rate_key(tenant_id: str) -> str:
    return f"ho_tenant:apply_failed:{tenant_id}"


def _throttle_or_record_failure(tenant_id: str) -> None:
    """Called only after a request is already rejected.

    The counter never gates a validly signed request: it is consulted after the
    signature check fails, so a flood of bad requests cannot block the next
    valid one.
    """
    if should_throttle(int(frappe.cache().get_value(_rate_key(tenant_id)) or 0), APPLY_LIMIT_PER_MINUTE):
        frappe.throw("Too many rejected config updates", frappe.RateLimitExceededError)
    count = int(frappe.cache().get_value(_rate_key(tenant_id)) or 0)
    frappe.cache().set_value(_rate_key(tenant_id), count + 1, expires_in_sec=60)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def apply_config():
    """Signed push from the cell agent. Fails closed on every check."""
    doc = frappe.get_doc(SETTINGS_DOCTYPE)
    # This site's own random secret (SecretStore ref written at provisioning).
    site_secret = frappe.conf.get("ho_tenant_agent_secret") or ""
    if not site_secret:
        # No secret configured: refuse rather than accept unsigned config.
        frappe.throw("apply_config is not configured on this site", frappe.PermissionError)
    if not doc.tenant_id:
        frappe.throw("site has no tenant id", frappe.PermissionError)

    body = frappe.request.get_data() or b""
    signature = frappe.get_request_header("X-HO-Signature") or ""
    # The site holds its own random per-tenant secret and verifies directly;
    # no master secret exists anywhere.
    if not verify_signature(body, signature, site_secret):
        # Rejected already: this is the only place the limiter applies.
        _throttle_or_record_failure(doc.tenant_id)
        frappe.throw("Invalid signature", frappe.PermissionError)

    # A validly signed request is never throttled; a failure past this point is
    # still counted so abuse cannot continue unnoticed.
    try:
        return _apply_signed(doc, body)
    except Exception:
        _throttle_or_record_failure(doc.tenant_id)
        raise


def _apply_signed(doc, body: bytes) -> dict:
    try:
        incoming = json.loads(body or b"{}")
    except ValueError:
        frappe.throw("Malformed payload", frappe.ValidationError)
    if not isinstance(incoming, dict):
        frappe.throw("Payload must be an object", frappe.ValidationError)
    if incoming.get("tenant_id") != doc.tenant_id:
        frappe.throw("Payload tenant_id does not match this site", frappe.PermissionError)
    if not timestamp_is_fresh(incoming.get("timestamp"), int(time.time()), SIGNATURE_WINDOW_SECONDS):
        frappe.throw("Payload timestamp missing or outside the allowed window", frappe.PermissionError)

    errors = validate_config(incoming)
    if errors:
        frappe.throw("; ".join(errors), frappe.ValidationError)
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
    frappe.cache().delete_value(_cache_key())
    return {"ok": True, "config_version": doc.config_version}
