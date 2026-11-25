"""Whitelisted endpoints for the Admin app.

Every call goes through `suite.suite_core.desk_admin`, which owns the rules
and the permission check. These wrappers exist only to normalise argument
shapes and to keep the app's API names stable.
"""

import json

import frappe

from suite.suite_core import desk_admin as admin


@frappe.whitelist()
def get_my_access() -> dict:
	"""What this signed-in account may open. Cheap; used by the shell."""
	return {
		"is_desk_admin": admin.is_desk_admin(),
		"disabled_apps": admin.disabled_apps(),
		"mail_configured": admin.mail_configured(),
	}


@frappe.whitelist()
def get_overview() -> dict:
	return admin.get_overview()


@frappe.whitelist()
def get_app_services() -> list[dict]:
	"""Deployment state of the service-backed apps, for the Admin console."""
	return admin.app_services()


@frappe.whitelist(allow_guest=True)
def service_gate(app: str | None = None) -> dict:
	"""Traefik forwardAuth gate for the two path-routed suite apps.

	Once `/duet` and `/sign` are served by Traefik, the SPA no longer sees the
	request, so the per-account switches need an edge check. Traefik allows the
	request only on a 2xx from here. Guests get 401 and an account with this app
	disabled gets 403; both are denied by the router.
	"""
	app_id = str(app or "").strip()
	# Traefik judges the HTTP status, not Frappe's RPC `status_code` field.
	# `http_status_code` is the one Frappe's response builder maps onto the
	# real HTTP response; without it forwardAuth sees a 200 and lets everyone in.
	def deny(code: int) -> dict:
		frappe.local.response["status_code"] = code
		frappe.local.response["http_status_code"] = code
		return {"ok": False}

	if app_id not in [service["id"] for service in admin.APP_SERVICES]:
		return deny(404)
	if frappe.session.user == "Guest":
		return deny(401)
	if app_id in admin.disabled_apps():
		return deny(403)
	return {"ok": True}


@frappe.whitelist()
def create_account(
	email: str,
	full_name: str,
	password: str | None = None,
	is_admin=False,
	with_mailbox=True,
	drive_quota_mb=0,
	mail_quota_mb=0,
	send_welcome=False,
	welcome_email: str | None = None,
) -> dict:
	return admin.create_account(
		email=email,
		full_name=full_name,
		password=password or None,
		is_admin=_truthy(is_admin),
		with_mailbox=_truthy(with_mailbox),
		drive_quota_mb=_int(drive_quota_mb),
		mail_quota_mb=_int(mail_quota_mb),
		send_welcome=_truthy(send_welcome),
		welcome_email=(welcome_email or "").strip() or None,
	)


@frappe.whitelist()
def send_sign_in_details(email: str, welcome_email: str | None = None) -> dict:
	"""Re-send the app link and a new temporary password to the given address."""
	return admin.send_sign_in_details(
		email=(email or "").strip().lower(),
		welcome_email=(welcome_email or "").strip().lower() or None,
	)


@frappe.whitelist()
def update_account(
	email: str,
	full_name: str | None = None,
	enabled=None,
	is_admin=None,
	disabled_apps=None,
	drive_quota_mb=None,
	mail_quota_mb=None,
	notes: str | None = None,
	password: str | None = None,
) -> dict:
	values = {}
	if full_name is not None:
		values["full_name"] = full_name
	if enabled is not None:
		values["enabled"] = _truthy(enabled)
	if is_admin is not None:
		values["is_admin"] = _truthy(is_admin)
	if disabled_apps is not None:
		values["disabled_apps"] = _apps(disabled_apps)
	if drive_quota_mb is not None:
		values["drive_quota_mb"] = _int(drive_quota_mb)
	if mail_quota_mb is not None:
		values["mail_quota_mb"] = _int(mail_quota_mb)
	if notes is not None:
		values["notes"] = notes
	if password:
		values["password"] = password
	return admin.update_account(email=email, **values)


@frappe.whitelist()
def delete_account(email: str, delete_files=False) -> dict:
	return admin.delete_account(email=email, delete_files=_truthy(delete_files))


def _apps(value) -> list[str]:
	if isinstance(value, str):
		value = json.loads(value or "[]")
	return list(value or [])


def _truthy(value) -> bool:
	if isinstance(value, str):
		return value.strip().lower() in ("1", "true", "yes", "on")
	return bool(value)


def _int(value, default: int = 0) -> int:
	try:
		return int(value)
	except (TypeError, ValueError):
		return default
