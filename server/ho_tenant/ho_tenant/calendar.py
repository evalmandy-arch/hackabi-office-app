"""Calendar integration for Booking (Track B).

The mail service's ``User Settings.app_password`` is the **mailbox** password
(JMAP/IMAP/SMTP and DAV all authenticate with it), so Booking must never
receive or rotate it: that would break the user's mail clients (decision #30).

Instead the suite offers:

- **read**: a free/busy-only ICS feed, authenticated by a long random token
  that is revocable and never logged; the feed is cached for at most five
  minutes and invalidated when the user's events change;
- **write**: a per-user webhook secret. Booking posts signed booking events
  (create, reschedule, cancel); each signature covers a timestamp and a
  booking UID, so replays and duplicate deliveries are harmless.

No mailbox credential is read, returned or rotated anywhere in this module.
"""

from __future__ import annotations

import hashlib
import hmac
import json

import frappe
from frappe.utils import add_days, cstr, get_datetime, now_datetime, nowdate

ACCESS_DOCTYPE = "HO Calendar Credential"
LINK_DOCTYPE = "HO Booking Link"
FEED_TTL_SECONDS = 300
SIGNATURE_WINDOW_SECONDS = 300
MAX_BODY_BYTES = 16 * 1024
RATE_LIMIT_PER_MINUTE = 60
FEED_DAYS_BACK = 7
FEED_DAYS_AHEAD = 60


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


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


# --------------------------------------------------------------------------- #
# Read: free/busy ICS feed
# --------------------------------------------------------------------------- #


def _feed_cache_key(user: str) -> str:
    return f"ho_tenant:ics_feed:{frappe.local.site}:{user}"


def invalidate_feed(user: str) -> None:
    """Drop the cached feed after the user's events change (see hooks)."""
    frappe.cache().delete_value(_feed_cache_key(user))


def _busy_events(user: str) -> list[dict]:
    start = add_days(nowdate(), -FEED_DAYS_BACK)
    end = add_days(nowdate(), FEED_DAYS_AHEAD)
    events = frappe.get_all(
        "Event",
        filters=[
            ["Event Participants", "reference_doctype", "=", "User"],
            ["Event Participants", "reference_docname", "=", user],
            ["starts_on", "<=", f"{end} 23:59:59"],
            ["ends_on", ">=", f"{start} 00:00:00"],
        ],
        fields=["name", "starts_on", "ends_on"],
        order_by="starts_on asc",
    )
    return [e for e in events if e.starts_on and e.ends_on]


def _ics_timestamp(value) -> str:
    return get_datetime(value).strftime("%Y%m%dT%H%M%SZ")


def _ics_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def build_free_busy_ics(user: str) -> str:
    """A minimal calendar: busy blocks only, no titles, attendees or details."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Home Office//Free Busy//EN",
        "CALSCALE:GREGORIAN",
        "X-WR-CALNAME:Busy",
    ]
    stamp = now_datetime().strftime("%Y%m%dT%H%M%SZ")
    for event in _busy_events(user):
        uid = hashlib.sha256(f"{user}:{event.name}".encode()).hexdigest()[:32]
        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid}@home-office",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{_ics_timestamp(event.starts_on)}",
            f"DTEND:{_ics_timestamp(event.ends_on)}",
            "SUMMARY:Busy",
            "TRANSP:OPAQUE",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


@frappe.whitelist(allow_guest=True)
def ics_feed(user: str, token: str):
    """Free/busy only; a wrong, revoked or missing token is indistinguishable."""
    record = frappe.db.get_value(
        ACCESS_DOCTYPE, user, ["ics_token_hash", "revoked_at"], as_dict=True
    ) if user else None
    if not record or record.revoked_at or not record.ics_token_hash:
        frappe.throw("Not permitted", frappe.PermissionError)
    if not hmac.compare_digest(record.ics_token_hash, _hash(token or "")):
        frappe.throw("Not permitted", frappe.PermissionError)
    if not frappe.db.get_value("User", user, "enabled"):
        frappe.throw("Not permitted", frappe.PermissionError)

    cached = frappe.cache().get_value(_feed_cache_key(user))
    if cached is None:
        cached = build_free_busy_ics(user)
        frappe.cache().set_value(_feed_cache_key(user), cached, expires_in_sec=FEED_TTL_SECONDS)
    # Frappe API methods JSON-encode return values, so serve the feed as a
    # download with an explicit calendar content type.
    frappe.local.response["filename"] = "busy.ics"
    frappe.local.response["filecontent"] = cached
    frappe.local.response["content_type"] = "text/calendar; charset=utf-8"
    frappe.local.response["type"] = "download"


def on_event_change(doc, method=None) -> None:
    """Invalidate each participant's cached feed when an event changes."""
    for row in doc.get("event_participants") or []:
        if row.reference_doctype == "User" and row.reference_docname:
            invalidate_feed(row.reference_docname)


# --------------------------------------------------------------------------- #
# Access endpoints (the caller's own OAuth access token)
# --------------------------------------------------------------------------- #


@frappe.whitelist()
def calendar_access():
    """This user's ICS feed URL and webhook secret (one per user)."""
    user = _current_user()
    if not frappe.db.get_value("User", user, "enabled"):
        frappe.throw("Account disabled", frappe.PermissionError)
    record = _active_record(user)
    secret = record.get_password("secret", raise_exception=False)
    if not secret:
        secret = frappe.generate_hash(length=48)
        record.secret = secret
        record.issued_at = now_datetime()
    token = frappe.generate_hash(length=64)
    record.ics_token_hash = _hash(token)
    record.save(ignore_permissions=True)
    invalidate_feed(user)
    base = cstr(frappe.conf.get("suite_calendar_url") or frappe.utils.get_url()).rstrip("/")
    return {
        "mode": "ics_webhooks",
        "ics_url": f"{base}/api/method/ho_tenant.calendar.ics_feed?user={user}&token={token}",
        "webhook_secret": secret,
        # Shown once; the stored value is only a hash.
        "note": "Store the ICS URL now: it is replaced on the next call.",
    }


@frappe.whitelist()
def revoke_calendar_access():
    """Invalidate the ICS token and webhook secret immediately."""
    user = _current_user()
    record = _record(user)
    record.secret = ""
    record.ics_token_hash = ""
    record.revoked_at = now_datetime()
    record.save(ignore_permissions=True)
    invalidate_feed(user)
    return {"revoked": True}


# --------------------------------------------------------------------------- #
# Write: signed booking webhook
# --------------------------------------------------------------------------- #


def _rate_ok(user: str) -> bool:
    key = f"ho_tenant:booking_webhook:{frappe.local.site}:{user}:{int(now_datetime().timestamp() // 60)}"
    count = frappe.cache().get_value(key) or 0
    if count >= RATE_LIMIT_PER_MINUTE:
        return False
    frappe.cache().set_value(key, count + 1, expires_in_sec=120)
    return True


def _signature_ok(secret: str, timestamp: str, body: bytes, signature: str) -> bool:
    if not timestamp.isdigit():
        return False
    age = abs(now_datetime().timestamp() - int(timestamp))
    if age > SIGNATURE_WINDOW_SECONDS:
        return False
    expected = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def _booking_link(uid: str):
    return frappe.get_doc(LINK_DOCTYPE, uid) if frappe.db.exists(LINK_DOCTYPE, uid) else None


@frappe.whitelist(allow_guest=True)
def booking_webhook():
    """Create, reschedule or cancel one booking in the user's own calendar.

    Headers: ``X-HO-Timestamp`` (unix seconds) and ``X-HO-Signature`` =
    HMAC-SHA256(secret, "<timestamp>.<raw body>").
    Payload: ``{user, booking_uid, action: create|reschedule|cancel, title?,
    starts_on?, ends_on?, description?}``.
    """
    body = frappe.request.get_data() or b""
    if len(body) > MAX_BODY_BYTES:
        frappe.throw("Payload too large", frappe.ValidationError)
    timestamp = cstr(frappe.get_request_header("X-HO-Timestamp"))
    signature = cstr(frappe.get_request_header("X-HO-Signature"))
    try:
        payload = json.loads(body)
        assert isinstance(payload, dict)
    except (ValueError, AssertionError):
        frappe.throw("Invalid payload", frappe.ValidationError)

    user = cstr(payload.get("user"))
    uid = cstr(payload.get("booking_uid"))
    action = cstr(payload.get("action") or "create")
    if not user or not uid or action not in {"create", "reschedule", "cancel"}:
        frappe.throw("Invalid payload", frappe.ValidationError)

    record = _record(user)
    if record.revoked_at:
        frappe.throw("Not permitted", frappe.PermissionError)
    secret = record.get_password("secret", raise_exception=False)
    if not secret or not _signature_ok(secret, timestamp, body, signature):
        frappe.throw("Invalid signature", frappe.PermissionError)
    if not frappe.db.get_value("User", user, "enabled"):
        frappe.throw("Not permitted", frappe.PermissionError)
    if not _rate_ok(user):
        frappe.throw("Too many requests", frappe.RateLimitExceededError)

    link = _booking_link(uid)
    if action == "cancel":
        if link and link.user == user and frappe.db.exists("Event", link.event):
            frappe.delete_doc("Event", link.event, ignore_permissions=True, force=True)
            frappe.delete_doc(LINK_DOCTYPE, uid, ignore_permissions=True, force=True)
            return {"cancelled": True}
        # Idempotent: a repeated cancel or an unknown UID is not an error.
        return {"cancelled": False}

    title = cstr(payload.get("title"))[:140] or "Booking"
    starts_on = cstr(payload.get("starts_on"))
    ends_on = cstr(payload.get("ends_on"))
    if not starts_on or not ends_on:
        frappe.throw("starts_on and ends_on are required", frappe.ValidationError)

    if action == "reschedule" and link and link.user == user and frappe.db.exists("Event", link.event):
        event = frappe.get_doc("Event", link.event)
        event.starts_on = starts_on
        event.ends_on = ends_on
        event.subject = title
        event.save(ignore_permissions=True)
        invalidate_feed(user)
        return {"created": False, "updated": event.name}

    if link:
        # A duplicate create for a known UID: nothing to do (idempotent).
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
    frappe.get_doc({"doctype": LINK_DOCTYPE, "booking_uid": uid, "user": user, "event": event.name}).insert(
        ignore_permissions=True
    )
    invalidate_feed(user)
    return {"created": True, "event": event.name}
