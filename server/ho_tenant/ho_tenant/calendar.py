"""Calendar integration for Booking (Track B).

The mail service's ``User Settings.app_password`` is the **mailbox** password
(JMAP/IMAP/SMTP and DAV all authenticate with it), so Booking must never
receive or rotate it: that would break the user's mail clients. See
``docs/DECISIONS.md`` and the design note in the fork.

Instead, the suite offers:

- a read side: the user's Calendar ICS feed URL (site config
  ``suite_calendar_ics_url``), which Booking can poll for busy times;
- a write side: a per-user **webhook secret** (this app owns it), which Booking
  uses to post signed booking events back here. The secret is stored in a
  Password field, is revocable, and has nothing to do with mailbox access.

Endpoints:

- ``calendar_access`` (whitelisted, not guest): called by Booking with the
  user's OAuth access token; returns the ICS URL and the webhook secret.
- ``revoke_calendar_access`` (whitelisted, not guest): invalidates the secret.
- ``booking_webhook`` (guest): Booking posts a signed booking event; the
  signature is HMAC-SHA256 over the raw body with that user's secret.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets

import frappe
from frappe.utils import cstr, now_datetime

ACCESS_DOCTYPE = "HO Calendar Credential"
ICS_URL_CONFIG = "suite_calendar_ics_url"


def _current_user() -> str:
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not permitted", frappe.PermissionError)
    return user


def _record(user: str):
    if frappe.db.exists(ACCESS_DOCTYPE, user):
        return frappe.get_doc(ACCESS_DOCTYPE, user)
    return frappe.get_doc({"doctype": ACCESS_DOCTYPE, "user": user})


def _active_record(user: str):
    record = _record(user)
    if record.revoked_at:
        frappe.throw("Access revoked; an administrator must re-enable it", frappe.PermissionError)
    return record


@frappe.whitelist()
def calendar_access():
    """This user's ICS feed URL and webhook secret (one per user)."""
    user = _current_user()
    if not frappe.db.get_value("User", user, "enabled"):
        frappe.throw("Account disabled", frappe.PermissionError)
    record = _active_record(user)
    secret = record.get_password("secret", raise_exception=False)
    if not secret:
        secret = secrets.token_urlsafe(32)
        record.secret = secret
        record.issued_at = now_datetime()
        record.save(ignore_permissions=True)
    return {
        "mode": "ics_webhooks",
        "ics_url": cstr(frappe.conf.get(ICS_URL_CONFIG)),
        "webhook_secret": secret,
    }


@frappe.whitelist()
def revoke_calendar_access():
    """Invalidate this user's webhook secret immediately."""
    user = _current_user()
    record = _record(user)
    record.secret = ""
    record.revoked_at = now_datetime()
    record.save(ignore_permissions=True)
    return {"revoked": True}


def _signature_ok(secret: str, body: bytes, signature: str) -> bool:
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


@frappe.whitelist(allow_guest=True)
def booking_webhook():
    """Create a Calendar event from a signed Booking event.

    Payload: ``{"user", "title", "starts_on", "ends_on", "description"?,
    "booking_uid"?}``. Idempotent per (user, starts_on, title).
    """
    body = frappe.request.get_data()
    signature = frappe.get_request_header("X-HO-Signature") or ""
    try:
        payload = json.loads(body)
    except ValueError:
        frappe.throw("Invalid payload", frappe.ValidationError)
    user = cstr(payload.get("user"))
    record = _record(user) if user else None
    if not record or record.revoked_at:
        frappe.throw("Not permitted", frappe.PermissionError)
    secret = record.get_password("secret", raise_exception=False)
    if not secret or not _signature_ok(secret, body, signature):
        frappe.throw("Invalid signature", frappe.PermissionError)
    if not frappe.db.get_value("User", user, "enabled"):
        frappe.throw("Not permitted", frappe.PermissionError)

    title = cstr(payload.get("title"))[:140] or "Booking"
    starts_on = cstr(payload.get("starts_on"))
    ends_on = cstr(payload.get("ends_on"))
    if not starts_on or not ends_on:
        frappe.throw("starts_on and ends_on are required", frappe.ValidationError)
    if frappe.db.exists("Event", {"starts_on": starts_on, "subject": title}):
        return {"created": False, "reason": "already exists"}

    event = frappe.get_doc(
        {
            "doctype": "Event",
            "subject": title,
            "starts_on": starts_on,
            "ends_on": ends_on,
            "event_type": "Private",
            "description": cstr(payload.get("description")),
        }
    )
    event.append("event_participants", {"reference_doctype": "User", "reference_docname": user})
    event.insert(ignore_permissions=True)
    return {"created": True, "event": event.name}
