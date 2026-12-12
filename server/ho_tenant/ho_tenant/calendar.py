"""Per-user CalDAV credentials (Track B).

A user signs in to Booking with the suite's OAuth provider and calls these
endpoints with the resulting **access token**. The credential is the mailbox
app password that the mail service (``User Settings.app_password``) uses for
``/dav/cal/``:

- ``issue_calendar_credential`` rotates that app password and returns it once
  over HTTPS. Rotating means every older copy stops working immediately.
- ``revoke_calendar_credential`` rotates it again and marks the user's record
  revoked, so a leaked credential is dead at the mail server, not just hidden.

Only the hash of the issued value is stored, and the record is keyed by user:
one credential per user, never shared. The plaintext password is never written
to the database, logs or the public config.
"""

from __future__ import annotations

import hashlib
import secrets

import frappe
from frappe.utils import now_datetime

CREDENTIAL_DOCTYPE = "HO Calendar Credential"
MAIL_SETTINGS_DOCTYPE = "User Settings"
APP_PASSWORD_FIELD = "app_password"


def _current_user() -> str:
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not permitted", frappe.PermissionError)
    return user


def _mailbox_settings(user: str):
    name = frappe.db.get_value(MAIL_SETTINGS_DOCTYPE, {"user": user}, "name")
    if not name:
        return None
    settings = frappe.get_doc(MAIL_SETTINGS_DOCTYPE, name, ignore_permissions=True)
    return settings if settings.meta.has_field(APP_PASSWORD_FIELD) else None


def _record(user: str):
    if frappe.db.exists(CREDENTIAL_DOCTYPE, user):
        return frappe.get_doc(CREDENTIAL_DOCTYPE, user)
    return frappe.get_doc({"doctype": CREDENTIAL_DOCTYPE, "user": user})


def _rotate(settings, user: str) -> str:
    # A new random app password invalidates every credential issued before it.
    password = secrets.token_urlsafe(32)
    settings.set(APP_PASSWORD_FIELD, password)
    settings.save(ignore_permissions=True)
    record = _record(user)
    record.credential_hash = hashlib.sha256(password.encode()).hexdigest()
    record.issued_at = now_datetime()
    record.revoked_at = None
    record.save(ignore_permissions=True)
    return password


@frappe.whitelist()
def issue_calendar_credential():
    """Return this user's CalDAV credential once; callers must store it."""
    user = _current_user()
    if not frappe.db.get_value("User", user, "enabled"):
        frappe.throw("Account disabled", frappe.PermissionError)
    if frappe.db.exists(CREDENTIAL_DOCTYPE, user) and frappe.db.get_value(CREDENTIAL_DOCTYPE, user, "revoked_at"):
        frappe.throw("Credential revoked; an administrator must re-enable it", frappe.PermissionError)
    settings = _mailbox_settings(user)
    if settings is None:
        frappe.throw("This site has no mailbox app-password store", frappe.ValidationError)
    password = _rotate(settings, user)
    return {
        "server_url": frappe.conf.get("suite_caldav_url") or "",
        "username": user,
        "password": password,
    }


@frappe.whitelist()
def revoke_calendar_credential():
    """Invalidate the user's CalDAV credential at the mail server."""
    user = _current_user()
    settings = _mailbox_settings(user)
    if settings is not None:
        _rotate(settings, user)
    record = _record(user)
    record.revoked_at = now_datetime()
    record.credential_hash = ""
    record.save(ignore_permissions=True)
    return {"revoked": True}
