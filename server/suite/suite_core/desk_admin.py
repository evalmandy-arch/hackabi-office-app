"""Desk administration: accounts, app access and usage limits.

One private workspace means one console, not a second control panel: this
module is the whole of it. It owns three things that belong together â€”

  * the desk accounts themselves (Frappe Users of type System User),
  * which Home Office apps each account may open, and
  * the two limits an account can be given: Drive space and mailbox space.

App access is stored as *disabled* apps, so an app added in a later release is
open to everyone without a migration. A brand-new account is therefore born
with every app and feature, which is the rule the workspace asked for.

The "Desk Access" DocType is created at runtime, the same way Rooms does it:
the record lives with the site's data rather than in the image, so rebuilding
the image can never drop the table.

The mail half talks to Stalwart's own administrative JMAP API (``x:Account``),
because Suite Cloud - which normally provisions mailboxes - is not configured
on this site. Credentials live in the site config, never in the image:

    suite_mail_admin_url       (default http://suite-mail:8080)
    suite_mail_admin_user      (default admin)
    suite_mail_admin_password  (required for mail features)
"""

import json
from html import escape as _escape_html
from typing import Any

import frappe
import httpx
from frappe import _
from frappe.utils import cint, flt, get_url, validate_email_address

from suite.utils import user_context

ACCESS = "Desk Access"

# The apps the console can switch on and off. Ids match src/apps/* and the
# router's app groups; Teams is the server-rendered Gameplan app at /g and
# Chat is the Raven app served at /raven by the same site. Chat additionally
# needs the Raven User role: Raven refuses anyone without it, so switching
# Chat on or off here also grants or revokes the role.
DESK_APPS = [
	{"id": "drive", "name": "Drive", "description": "Files, folders and sharing"},
	{"id": "converter", "name": "Converter", "description": "Convert documents and images"},
	{"id": "forms", "name": "Forms", "description": "Forms and responses"},
	{"id": "slides", "name": "Slides", "description": "Presentations"},
	{"id": "writer", "name": "Writer", "description": "Documents"},
	{"id": "sheets", "name": "Sheets", "description": "Spreadsheets"},
	{"id": "meet", "name": "Meet", "description": "Calls and meetings"},
	{"id": "mail", "name": "Mail", "description": "Email"},
	{"id": "calendar", "name": "Calendar", "description": "Calendars and events"},
		{"id": "teams", "name": "Teams", "description": "Chat and channels"},
	{"id": "raven", "name": "Chat", "description": "Chat and direct messages"},
	# Pinned upstream services integrated into the suite at /duet and /sign.
	# Their access switches live here with every other app; their deployment
	# state is reported by app_services() below.
	{"id": "duet", "name": "Duet", "description": "Proactive AI teammate"},
	{"id": "sign", "name": "Sign", "description": "Send, sign and seal documents"},
]
APP_IDS = [app["id"] for app in DESK_APPS]

_READY = False


# --------------------------------------------------------------------------- #
# Schema
# --------------------------------------------------------------------------- #

def ensure_schema() -> None:
	"""Create the Desk Access DocType and seed existing staff, once."""
	global _READY
	if _READY:
		return
	_READY = True

	if not frappe.db.exists("DocType", ACCESS):
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": ACCESS,
				"module": "Suite Core",
				"custom": 1,
				"istable": 0,
				"editable_grid": 1,
				"autoname": "field:user",
				"naming_rule": "By fieldname",
				"track_changes": 1,
				"sort_field": "modified",
				"sort_order": "DESC",
				"index_web_pages_for_search": 0,
				"fields": [
					{
						"fieldname": "user",
						"label": "User",
						"fieldtype": "Link",
						"options": "User",
						"reqd": 1,
						"unique": 1,
						"in_list_view": 1,
					},
					{
						"fieldname": "is_admin",
						"label": "Desk Admin",
						"fieldtype": "Check",
						"default": "0",
						"in_list_view": 1,
					},
					{
						"fieldname": "disabled_apps",
						"label": "Disabled Apps",
						"fieldtype": "Small Text",
						"default": "[]",
						"description": "JSON list of app ids this account may not open.",
					},
					{
						"fieldname": "column_break_limits",
						"fieldtype": "Column Break",
					},
					{
						"fieldname": "drive_quota_mb",
						"label": "Drive Space (MB)",
						"fieldtype": "Int",
						"default": "0",
						"description": "0 means unlimited.",
					},
					{
						"fieldname": "mail_quota_mb",
						"label": "Mailbox Space (MB)",
						"fieldtype": "Int",
						"default": "0",
						"description": "0 means unlimited.",
					},
					{
						"fieldname": "mail_disabled",
						"label": "Mailbox Locked",
						"fieldtype": "Check",
						"default": "0",
						"read_only": 1,
					},
					{
						"fieldname": "notes",
						"label": "Notes",
						"fieldtype": "Small Text",
					},
				],
				"permissions": [
					{
						"role": "System Manager",
						"read": 1,
						"write": 1,
						"create": 1,
						"delete": 1,
						"share": 1,
					}
				],
			}
		).insert(ignore_permissions=True)
		frappe.db.commit()
		_seed_existing_staff()
	_backfill_chat_access()


def _seed_existing_staff() -> None:
	"""Give everyone who could already sign in a row - and admin rights.

	This runs exactly once, when the table is first created, so the people who
	have been running the desk keep running it. Accounts created afterwards
	start without admin rights unless the console grants them.
	"""
	for user in _system_users():
		if frappe.db.exists(ACCESS, user):
			continue
		frappe.get_doc({"doctype": ACCESS, "user": user, "is_admin": 1}).insert(
			ignore_permissions=True
		)


def _disabled_ids(value) -> list[str]:
	try:
		apps = json.loads(value or "[]")
	except ValueError:
		return []
	return [str(app) for app in apps if app]


def _backfill_chat_access() -> None:
	"""Open the Chat app to everyone who may sign in.

	Raven refuses anyone without the Raven User role, so a new app can only be
	open by default if the matching role is granted with it. This runs once per
	process at schema time; it grants the role to every enabled System User
	whose disabled list does not switch Chat off, and revokes it from anyone
	whose list does. Administrator is covered too; Guest never is.
	"""
	if not frappe.db.exists("Role", "Raven User"):
		frappe.get_doc({"doctype": "Role", "role_name": "Raven User", "desk_access": 1}).insert(
			ignore_permissions=True
		)
	users = frappe.get_all(
		"User",
		filters={"user_type": "System User", "enabled": 1, "name": ["not in", ["Guest"]]},
		pluck="name",
	)
	for user in users:
		disabled = frappe.db.get_value(ACCESS, {"user": user}, "disabled_apps") if _table_ready() else None
		_set_role(user, "Raven User", "raven" not in _disabled_ids(disabled))


def _sync_chat_access(user: str, disabled_apps: str) -> None:
	"""Grant or revoke the Raven User role with the Chat switch."""
	_set_role(user, "Raven User", "raven" not in _disabled_ids(disabled_apps))


def _table_ready() -> bool:
	return bool(frappe.db.exists("DocType", ACCESS))


def _system_users() -> list[str]:
	return frappe.get_all(
		"User",
		filters={"user_type": "System User", "enabled": 1, "name": ["not in", ["Administrator", "Guest"]]},
		pluck="name",
	)


# --------------------------------------------------------------------------- #
# Access
# --------------------------------------------------------------------------- #

def is_desk_admin(user: str | None = None) -> bool:
	"""Whether this account may open the Admin app.

	Administrator and System Manager always may. Before the table exists, every
	System User may - that is the bootstrap that lets the first console run and
	seed itself.
	"""
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	if user == "Guest":
		return False
	if "System Manager" in frappe.get_roles(user):
		return True
	if not _table_ready():
		return frappe.db.get_value("User", user, "user_type") == "System User"
	return bool(frappe.db.get_value(ACCESS, {"user": user}, "is_admin"))


def disabled_apps(user: str | None = None) -> list[str]:
	"""The app ids this account may not open (unknown ids are ignored)."""
	user = user or frappe.session.user
	if user == "Guest" or not _table_ready():
		return []
	value = frappe.db.get_value(ACCESS, {"user": user}, "disabled_apps")
	if not value:
		return []
	try:
		apps = json.loads(value)
	except ValueError:
		return []
	return [app for app in apps if app in APP_IDS]


def require_admin() -> str:
	user = frappe.session.user
	if not is_desk_admin(user):
		frappe.throw(_("Only a Desk Admin can manage desk accounts."), frappe.PermissionError)
	ensure_schema()
	return user


def _access_doc(user: str) -> "frappe.Document":
	ensure_schema()
	name = frappe.db.get_value(ACCESS, {"user": user})
	if name:
		return frappe.get_doc(ACCESS, name)
	return frappe.get_doc({"doctype": ACCESS, "user": user})


def _save_access(user: str, **values) -> None:
	doc = _access_doc(user)
	if not doc.name:
		# Admin-created accounts start with every app open; only an explicit
		# disabled list narrows that.
		doc.disabled_apps = "[]"
	for field, value in values.items():
		doc.set(field, value)
	doc.save(ignore_permissions=True)
	_sync_chat_access(user, doc.disabled_apps or "[]")


# --------------------------------------------------------------------------- #
# Stalwart administrative JMAP
# --------------------------------------------------------------------------- #

def _mail_config() -> tuple[str, str, str] | None:
	url = frappe.conf.get("suite_mail_admin_url") or "http://suite-mail:8080"
	user = frappe.conf.get("suite_mail_admin_user") or "admin"
	password = frappe.conf.get("suite_mail_admin_password")
	if not password:
		return None
	return url.rstrip("/"), user, password


def mail_configured() -> bool:
	return _mail_config() is not None


def _jmap(method: str, args: dict[str, Any], timeout: float = 20.0) -> dict:
	config = _mail_config()
	if not config:
		frappe.throw(
			_(
				"Mail administration is not configured on this site (suite_mail_admin_password is missing)."
			)
		)
	url, user, password = config
	payload = {
		"using": ["urn:ietf:params:jmap:core", "urn:stalwart:jmap"],
		"methodCalls": [[method, args, "c1"]],
	}
	try:
		response = httpx.post(
			f"{url}/jmap", auth=(user, password), json=payload, timeout=timeout
		)
		response.raise_for_status()
		data = response.json()
	except Exception as error:
		frappe.throw(_("The mail server could not be reached: {0}").format(error))

	kind, body, _call_id = data["methodResponses"][0]
	if kind == "error":
		frappe.throw(
			_("The mail server refused the request: {0}").format(body.get("description") or kind)
		)
	return body


def _admin_account_id() -> str:
	cached = getattr(frappe.local, "_desk_admin_account_id", None)
	if cached:
		return cached
	url, user, password = _mail_config()
	try:
		session = httpx.get(f"{url}/jmap/session", auth=(user, password), timeout=20).json()
		account = session["primaryAccounts"]["urn:stalwart:jmap"]
	except Exception as error:
		frappe.throw(_("The mail server could not be reached: {0}").format(error))
	frappe.local._desk_admin_account_id = account
	return account


def _domain_id(domain: str | None = None) -> str | None:
	"""The id of the mail domain accounts are created in."""
	body = _jmap("x:Domain/get", {"accountId": _admin_account_id(), "ids": None})
	domains = body.get("list") or []
	wanted = domain or frappe.conf.get("suite_mail_domain")
	for row in domains:
		if wanted and row.get("name") != wanted:
			continue
		if row.get("enable"):
			return row["id"]
	return None


def _mail_accounts() -> dict[str, dict]:
	"""Every mailbox on the server, keyed by address (empty map if unreachable)."""
	if not mail_configured():
		return {}
	try:
		body = _jmap("x:Account/get", {"accountId": _admin_account_id(), "ids": None})
	except Exception:
		return {}
	accounts = {}
	for row in body.get("list") or []:
		if row.get("@type") != "User" or not row.get("emailAddress"):
			continue
		accounts[row["emailAddress"].lower()] = {
			"id": row["id"],
			"used": cint(row.get("usedDiskQuota")),
			"quota": cint((row.get("quotas") or {}).get("maxDiskQuota")),
			"wildcard": bool((row.get("aliases") or {}).get("*")),
		}
	return accounts


def _create_mailbox(email: str, display_name: str, quota_mb: int) -> str:
	"""Create the mailbox and return its server id."""
	local, _separator, domain = email.partition("@")
	domain_id = _domain_id(domain)
	if not domain_id:
		frappe.throw(_("The mail domain {0} does not exist on the server.").format(domain))

	password = frappe.generate_hash(length=24)
	account = {
		"@type": "User",
		"name": local,
		"domainId": domain_id,
		"description": display_name or email,
		"credentials": {"0": {"@type": "Password", "secret": password}},
		"roles": {"@type": "User"},
	}
	if quota_mb:
		account["quotas"] = {"maxDiskQuota": quota_mb * 1024 * 1024}

	body = _jmap(
		"x:Account/set",
		{"accountId": _admin_account_id(), "create": {"0": account}},
	)
	created = (body.get("created") or {}).get("0")
	if not created:
		reason = (body.get("notCreated") or {}).get("0", {}).get("description")
		frappe.throw(_("The mailbox could not be created: {0}").format(reason or "unknown error"))

	_link_mailbox(email, created["id"], password, display_name)
	return created["id"]


def _link_mailbox(email: str, account_id: str, password: str, display_name: str) -> None:
	"""Wire the server mailbox into Frappe's mail app for that user.

	Same rows the upstream signup writes: User Settings carries the credentials,
	JMAP Account names the server account, User Account links the two to the
	user. Mail and Calendar then treat it as the personal account.
	"""
	if not frappe.db.exists("User Settings", {"user": email}):
		frappe.get_doc({"doctype": "User Settings", "user": email}).insert(ignore_permissions=True)

	settings = frappe.get_doc("User Settings", {"user": email})
	settings.username = email
	settings.app_password = password
	settings.backup_email = settings.backup_email or email
	settings.save(ignore_permissions=True)

	if not frappe.db.exists("JMAP Account", account_id):
		with user_context(email):
			account = frappe.get_doc(
				{"doctype": "JMAP Account", "account_id": account_id, "_name": email, "is_personal": 1}
			)
			account.flags.user = email
			account.insert(ignore_permissions=True)
			if not account.default_outgoing_email:
				account.db_set("default_outgoing_email", email, update_modified=False)

	if not frappe.db.exists("User Account", {"user": email, "account": account_id}):
		frappe.get_doc(
			{"doctype": "User Account", "user": email, "account": account_id}
		).insert(ignore_permissions=True)


def _set_mailbox_quota(account_id: str, quota_mb: int) -> None:
	quotas = {"maxDiskQuota": quota_mb * 1024 * 1024} if quota_mb else {}
	body = _jmap(
		"x:Account/set",
		{
			"accountId": _admin_account_id(),
			"update": {account_id: {"@type": "User", "quotas": quotas}},
		},
	)
	if account_id in (body.get("notUpdated") or {}):
		reason = body["notUpdated"][account_id].get("description")
		frappe.throw(_("The mailbox limit could not be set: {0}").format(reason or "unknown error"))


def _set_mailbox_password(account_id: str, password: str) -> None:
	_jmap(
		"x:Account/set",
		{
			"accountId": _admin_account_id(),
			"update": {
				account_id: {
					"@type": "User",
					"credentials": {"0": {"@type": "Password", "secret": password}},
				}
			},
		},
	)


def _lock_mailbox(account_id: str) -> None:
	"""Revoke the mailbox's only credential: nothing can sign in to it."""
	_jmap(
		"x:Account/set",
		{
			"accountId": _admin_account_id(),
			"update": {account_id: {"@type": "User", "credentials": {}}},
		},
	)


def _delete_mailbox(account_id: str) -> None:
	try:
		_jmap(
			"x:Account/set",
			{"accountId": _admin_account_id(), "destroy": [account_id]},
		)
	except Exception:
		frappe.log_error(title=f"Could not delete the mailbox {account_id}")


# --------------------------------------------------------------------------- #
# Drive
# --------------------------------------------------------------------------- #

def _drive_settings(user: str) -> "frappe.Document":
	if frappe.db.exists("Drive Settings", user):
		return frappe.get_doc("Drive Settings", user)
	return frappe.get_doc({"doctype": "Drive Settings", "user": user})


def _set_drive_quota(user: str, quota_mb: int) -> None:
	doc = _drive_settings(user)
	doc.quota = quota_mb
	doc.save(ignore_permissions=True)


def _drive_usage(user: str) -> int:
	"""Bytes this account owns in Drive (folder placeholders carry no size)."""
	total = frappe.db.sql(
		"select coalesce(sum(file_size), 0) from `tabFile` where owner = %s and ifnull(is_folder, 0) = 0",
		(user,),
	)[0][0]
	return cint(total)


# --------------------------------------------------------------------------- #
# Sign-in details by email
# --------------------------------------------------------------------------- #

def _welcome_parts(full_name: str, email: str, password: str, is_reset: bool = False):
	"""The subject and both bodies of a new user's welcome email."""
	app_url = get_url().rstrip("/")
	greeting = f"Hi {_escape_html((full_name or email).strip().partition(' ')[0])},"
	if is_reset:
		password_line_html = (
			f'<p style="margin:0 0 14px;font-size:15px;line-height:22px;color:#1f2937">'
			f'A new temporary password has been set for you:</p>'
		)
		password_line_text = "A new temporary password has been set for you."
	else:
		password_line_html = ""
		password_line_text = ""
	password_block_html = (
		f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
		f'style="margin:0 0 18px;border-collapse:collapse"><tr><td '
		f'style="background:#f7f9fc;border:1px solid #dbe3ee;border-radius:8px;padding:14px 16px;font-size:15px;line-height:26px;color:#071f3a">'
		f'<span style="display:inline-block;width:92px">Username</span><strong>{_escape_html(email)}</strong><br>'
		f'<span style="display:inline-block;width:92px">Password</span><strong>{_escape_html(password)}</strong>'
		f'</td></tr></table>'
	)
	password_block_text = f"Username: {email}\nPassword: {password}\n"

	html = f"""<!doctype html>
<html>
<body style="margin:0;background:#f7f9fc;font-family:'Source Sans 3',SourceSansPro,Helvetica,Arial,sans-serif">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="padding:28px 0 24px">
<tr><td align="center">
<table role="presentation" width="520" cellpadding="0" cellspacing="0" style="max-width:520px;background:#ffffff;border:1px solid #e2e8f0;border-radius:12px;overflow:hidden">
<tr><td style="background:#071f3a;padding:18px 24px;color:#d9a441;font-size:12px;letter-spacing:.18em;text-transform:uppercase">Hackabi Home Office</td></tr>
<tr><td style="padding:26px 28px 8px">
<p style="margin:0 0 14px;font-size:15px;line-height:22px;color:#1f2937">{greeting}</p>
<p style="margin:0 0 14px;font-size:15px;line-height:22px;color:#1f2937">Welcome to your <strong>Home Office desk</strong> â€” mail, calendar, Teams chat, files and documents in one place. Everything you need to get going is below.</p>

<p style="margin:0 0 8px;font-size:13px;font-weight:600;color:#071f3a;text-transform:uppercase;letter-spacing:.08em">Get the app</p>
<p style="margin:0 0 14px;font-size:15px;line-height:22px;color:#1f2937">Open <a href="{app_url}" style="color:#1e5fa8;text-decoration:none;font-weight:600">{app_url}</a> in any modern browser â€” computer or phone. It works like a desktop app, and on your phone you can put it on the home screen: <strong>Android</strong>: â‹® menu â†’ â€œAdd to Home screenâ€; <strong>iPhone</strong>: Share â†’ â€œAdd to Home Screenâ€.</p>

<p style="margin:0 0 8px;font-size:13px;font-weight:600;color:#071f3a;text-transform:uppercase;letter-spacing:.08em">Sign in</p>
{password_line_html}
{password_block_html}
<p style="margin:0 0 18px;font-size:15px;line-height:22px;color:#1f2937">For your security, change this password after your first sign-in. This email is private â€” do not forward it.</p>
<p style="margin:0 0 4px;font-size:15px;line-height:22px;color:#1f2937">Problems signing in or stuck anywhere? Reply to this email or write to <a href="mailto:hello@hackabi.com" style="color:#1e5fa8;text-decoration:none">hello@hackabi.com</a> and the team will help.</p>
<p style="margin:0 0 14px;font-size:13px;line-height:19px;color:#6b7280">If you were not expecting this, you can ignore the email.</p>
</td></tr>
<tr><td style="padding:16px 28px;border-top:1px solid #e2e8f0;font-size:12px;color:#6b7280">Hackabi Home Office Â· <a href="https://hackabi.com" style="color:#1e5fa8;text-decoration:none">hackabi.com</a></td></tr>
</table>
</td></tr>
</table>
</body>
</html>"""
	text = (
		f"{greeting}\n\n"
		f"Welcome to your Home Office desk â€” mail, calendar, Teams chat, files and documents in one place.\n\n"
		f"Get the app\n"
		f"Open {app_url} in any modern browser â€” computer or phone. On your phone, add it to the home screen: Android: menu -> Add to Home screen; iPhone: Share -> Add to Home Screen.\n\n"
		f"Sign in\n"
		f"{password_line_text}\n"
		f"{password_block_text}\n"
		f"Change this password after your first sign-in. Do not forward this email.\n\n"
		f"Problems signing in? Reply to this email or write to hello@hackabi.com.\n\n"
		f"If you were not expecting this, you can ignore the email.\n\n"
		f"Hackabi Home Office Â· https://hackabi.com\n"
	)
	subject = "Your Hackabi Home Office account"
	return subject, html, text


def _default_outgoing_account() -> "frappe.Document | None":
	accounts = frappe.get_all(
		"Email Account",
		filters={"default_outgoing": 1, "enable_outgoing": 1},
		fields=["name"],
	)
	if not accounts:
		return None
	return frappe.get_doc("Email Account", accounts[0]["name"])


def _send_smtp_mail(recipients: list[str], subject: str, html: str, text: str) -> None:
	"""Send immediately over the default outgoing account's SMTP.

	Never touches the email queue, so no copy of the message (or its
	temporary password) is stored in this site's database.
	"""
	import smtplib
	from email.message import EmailMessage
	from email.utils import formataddr

	account = _default_outgoing_account()
	if not account:
		frappe.throw(_("No default outgoing email account is configured on this site."))
	password = account.get_password("password", raise_exception=False)
	if not password:
		frappe.throw(_("The default outgoing email account has no password stored."))

	port = int(account.smtp_port or (587 if account.use_tls else 465))

	message = EmailMessage()
	message["Subject"] = subject
	message["From"] = formataddr(("Hackabi Home Office", account.email_id))
	message["To"] = ", ".join(recipients)
	message.set_content(text)
	message.add_alternative(html, subtype="html")

	if account.use_ssl_for_outgoing:
		server = smtplib.SMTP_SSL(account.smtp_server, port, timeout=20)
	else:
		server = smtplib.SMTP(account.smtp_server, port, timeout=20)
	try:
		if account.use_tls and not account.use_ssl_for_outgoing:
			server.starttls()
		server.login(account.email_id, password)
		server.send_message(message)
	finally:
		server.quit()


def _send_welcome_details(
	email: str,
	full_name: str,
	password: str,
	recipient: str | None = None,
	is_reset: bool = False,
) -> str:
	"""Email the sign-in details. Returns the address it was sent to."""
	target = (recipient or "").strip().lower()
	if not target:
		frappe.throw(_("The sign-in details need an address to go to."))
	validate_email_address(target, throw=True)
	subject, html, text = _welcome_parts(full_name, email, password, is_reset=is_reset)
	try:
		_send_smtp_mail([target], subject, html, text)
	except Exception as error:
		frappe.log_error(title=f"Desk admin: the sign-in details for {email} could not be sent")
		frappe.throw(_("The sign-in details could not be sent: {0}").format(error))
	return target


# --------------------------------------------------------------------------- #
# Rows
# --------------------------------------------------------------------------- #

def _row(user: str, mail: dict[str, dict]) -> dict:
	user_doc = frappe.db.get_value(
		"User",
		user,
		["email", "full_name", "enabled", "user_type", "last_active", "creation"],
		as_dict=True,
	)
	access = frappe.db.get_value(
		ACCESS,
		{"user": user},
		["is_admin", "disabled_apps", "drive_quota_mb", "mail_quota_mb", "mail_disabled", "notes"],
		as_dict=True,
	) or frappe._dict()
	try:
		disabled = json.loads(access.get("disabled_apps") or "[]")
	except ValueError:
		disabled = []

	mailbox = mail.get((user_doc.email or "").lower())
	mail_settings = frappe.db.get_value(
		"User Settings", {"user": user}, ["username"], as_dict=True
	)

	return {
		"user": user,
		"email": user_doc.email,
		"full_name": user_doc.full_name,
		"enabled": bool(user_doc.enabled),
		"last_active": user_doc.last_active,
		"creation": user_doc.creation,
		"is_admin": bool(access.get("is_admin")) or user == "Administrator",
		"is_protected": user == "Administrator",
		"disabled_apps": [app for app in disabled if app in APP_IDS],
		"drive_quota_mb": cint(access.get("drive_quota_mb")),
		"drive_used_mb": round(_drive_usage(user) / (1024 * 1024), 1),
		"mail_address": (mail_settings or {}).get("username") or "",
		"mail_account_id": (mailbox or {}).get("id"),
		"mail_quota_mb": round((mailbox or {}).get("quota", 0) / (1024 * 1024)) or cint(access.get("mail_quota_mb")),
		"mail_used_mb": round((mailbox or {}).get("used", 0) / (1024 * 1024), 1),
		"mail_disabled": bool(access.get("mail_disabled")),
		"notes": access.get("notes") or "",
	}


# --------------------------------------------------------------------------- #
# Console API
# --------------------------------------------------------------------------- #

def get_overview() -> dict:
	"""Everything the console draws: the app list and every desk account."""
	require_admin()
	mail = _mail_accounts()
	# A desk account is a System User - but an account created while its role
	# was still Website-only (an older console bug) would otherwise vanish from
	# this list while still owning its mailbox and files. Anyone with a Desk
	# Access row stays visible so the mistake can be repaired from here.
	users = frappe.get_all(
		"User",
		filters={"name": ["not in", ["Guest", "Administrator"]]},
		pluck="name",
		order_by="creation asc",
	)
	with_access = set(frappe.get_all(ACCESS, pluck="user"))
	users = [
		user
		for user in users
		if user in with_access or frappe.db.get_value("User", user, "user_type") == "System User"
	]
	rows = [_row(user, mail) for user in users]
	rows.insert(
		0,
		_row("Administrator", mail) | {"is_admin": True, "is_protected": True},
	)
	return {
		"apps": DESK_APPS,
		"accounts": rows,
		"mail_configured": mail_configured(),
		"mail_domain": (
			(frappe.conf.get("suite_mail_domain") or "")
			or next((d["name"] for d in (_mail_domains() or [])), "")
		),
		"current_user": frappe.session.user,
	}


# Pinned services served under paths on this site. Their admin switches are in
# DESK_APPS above; this list is what the Admin console reports as deployment
# state. Keys are read from site config (`bench set-config ...`), never from
# the image, and are never returned to the browser.
APP_SERVICES = [
	{
		"id": "duet",
		"name": "Duet",
		"path": "/duet",
		"description": "Proactive AI teammate (CopilotKit/OpenDuet)",
		"url_key": "suite_duet_url",
		"default_url": "http://office-duet:3010",
		"required_keys": ["suite_duet_intelligence_key", "suite_duet_model_key"],
	},
	{
		"id": "sign",
		"name": "Sign",
		"path": "/sign",
		"description": "Send, sign and seal documents (NYLLON-SOFTWARE/SignuDoc)",
		"url_key": "suite_sign_url",
		"default_url": "http://office-signudoc:3000",
		# SignuDoc runs in local capture mode without a Resend key; the Drive
		# API treats either the service URL or the Resend key as configuration.
		# The Admin card must report the same thing or it says "Needs setup"
		# for a service that is actually ready.
		"any_keys": ["suite_sign_url", "suite_sign_resend_key"],
	},
]


def app_services() -> list[dict]:
	"""Deployment state of the two service-backed apps, for the Admin console.

	`configured` is a site-config question (are the keys present); `reachable`
	is a short, best-effort probe of the internal service URL. A failure here
	never breaks the console: it is a status card, not a login gate.
	"""
	require_admin()
	result = []
	for service in APP_SERVICES:
		if service.get("any_keys"):
			configured = any(frappe.conf.get(key) for key in service["any_keys"])
		else:
			configured = all(frappe.conf.get(key) for key in service.get("required_keys", []))
		url = frappe.conf.get(service["url_key"]) or service["default_url"]
		reachable = False
		try:
			reachable = httpx.get(url, timeout=1.5, follow_redirects=False).status_code < 500
		except Exception:
			reachable = False
		status = "Ready" if configured and reachable else ("Needs setup" if not configured else "Offline")
		result.append(
			{
				"id": service["id"],
				"name": service["name"],
				"path": service["path"],
				"description": service["description"],
				"configured": bool(configured),
				"reachable": bool(reachable),
				"status": status,
			}
		)
	return result


def _mail_domains() -> list[dict]:
	if not mail_configured():
		return []
	try:
		body = _jmap("x:Domain/get", {"accountId": _admin_account_id(), "ids": None})
	except Exception:
		return []
	return [{"id": row["id"], "name": row.get("name")} for row in body.get("list") or []]


def create_account(
	email: str,
	full_name: str,
	password: str | None = None,
	is_admin: bool = False,
	with_mailbox: bool = True,
	drive_quota_mb: int = 0,
	mail_quota_mb: int = 0,
	send_welcome: bool = False,
	welcome_email: str | None = None,
) -> dict:
	require_admin()

	email = (email or "").strip().lower()
	validate_email_address(email, throw=True)
	if frappe.db.exists("User", email):
		frappe.throw(_("An account with {0} already exists.").format(frappe.bold(email)))
	if not (full_name or "").strip():
		frappe.throw(_("A full name is required."))
	if welcome_email:
		validate_email_address(welcome_email.strip().lower(), throw=True)
	if send_welcome and not (welcome_email or "").strip():
		# A new mailbox is unreadable until the person signs in â€” credentials
		# sent there never arrive. Insist on the designated address.
		frappe.throw(
			_("Enter the email address the sign-in details should go to (the person's existing address, e.g. their Gmail), or turn off 'Email the sign-in details'.")
		)

	if with_mailbox and mail_configured():
		# Stalwart only owns the domains the desk is the mail authority for.
		# Fail before the user is inserted rather than leaving a half-created account.
		domain = email.rpartition("@")[2].lower()
		allowed = [d["name"].lower() for d in _mail_domains() if d.get("name")]
		if allowed and domain not in allowed:
			frappe.throw(
				_("Mailboxes can only be created on {0}. Use an address like name@{1}.").format(
					frappe.bold(", ".join(sorted(allowed))), sorted(allowed)[0]
				)
			)

	if send_welcome and not password:
		# A blank password means nobody knows it. Generate a throwaway one so
		# the welcome email can carry the way in; they change it on day one.
		password = frappe.generate_hash(length=16)

	first_name, _separator, last_name = (full_name or email).strip().partition(" ")

	# `Desk User` (desk_access=1) is what makes the new account a System User;
	# `Suite User` alone has desk_access=0, which Frappe reads as a Website User
	# that the desk cannot sign in with.
	roles = ["Suite User", "Desk User", "Raven User"] + (["Desk Admin"] if is_admin else [])
	for role in roles:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(
				ignore_permissions=True
			)

	user = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": first_name,
			"last_name": last_name,
			"user_type": "System User",
			"enabled": 1,
			"send_welcome_email": 0,
			"roles": [{"role": role} for role in roles],
		}
	)
	if password:
		user.new_password = password
	user.flags.ignore_permissions = True
	user.insert()

	# Frappe derives the type from the roles; double-check so a wrong cached
	# role row can never strand the account as a Website User.
	if frappe.db.get_value("User", email, "user_type") != "System User":
		frappe.db.set_value("User", email, "user_type", "System User", update_modified=False)

	_save_access(
		email,
		is_admin=1 if is_admin else 0,
		disabled_apps="[]",
		drive_quota_mb=cint(drive_quota_mb),
		mail_quota_mb=cint(mail_quota_mb),
	)
	_set_drive_quota(email, cint(drive_quota_mb))

	mail_error = None
	if with_mailbox and mail_configured():
		try:
			_create_mailbox(email, full_name, cint(mail_quota_mb))
		except Exception as error:
			mail_error = str(getattr(error, "message", None) or error)
			frappe.log_error(title=f"Desk admin: no mailbox for {email}")

	welcome_recipient = None
	welcome_sent = False
	welcome_error = None
	if send_welcome:
		try:
			welcome_recipient = _send_welcome_details(email, full_name, password, welcome_email)
			welcome_sent = True
		except Exception as error:
			welcome_error = str(getattr(error, "message", None) or error)
			frappe.log_error(title=f"Desk admin: no welcome email for {email}")

	mail = _mail_accounts()
	row = _row(email, mail)
	row["mail_error"] = mail_error
	row["welcome_sent"] = welcome_sent
	row["welcome_recipient"] = welcome_recipient or ""
	row["welcome_error"] = welcome_error
	return row


def update_account(
	email: str,
	full_name: str | None = None,
	enabled: bool | None = None,
	is_admin: bool | None = None,
	disabled_apps: list[str] | str | None = None,
	drive_quota_mb: int | None = None,
	mail_quota_mb: int | None = None,
	notes: str | None = None,
	password: str | None = None,
) -> dict:
	require_admin()

	if not frappe.db.exists("User", email):
		frappe.throw(_("No such account: {0}").format(frappe.bold(email)))

	if email != "Administrator" and frappe.db.get_value("User", email, "user_type") != "System User":
		# Repair an account created while the console still let desk accounts
		# stay Website Users: give it the role and the type it needs.
		_set_role(email, "Desk User", True)
		frappe.db.set_value("User", email, "user_type", "System User", update_modified=False)

	if email == "Administrator":
		# Its name and rights are fixed; only limits and app access apply.
		if full_name is not None or enabled is not None or is_admin is not None:
			frappe.throw(_("The Administrator account cannot be renamed, disabled or demoted."))

	values: dict[str, Any] = {}

	if full_name is not None and email != "Administrator":
		first_name, _separator, last_name = (full_name or email).strip().partition(" ")
		frappe.db.set_value("User", email, {"full_name": full_name, "first_name": first_name, "last_name": last_name})

	if enabled is not None and email != "Administrator":
		frappe.db.set_value("User", email, "enabled", 1 if enabled else 0)
		_mirror_mail_lock(email, bool(enabled))

	if is_admin is not None and email != "Administrator":
		_assert_not_last_admin(email, is_admin)
		values["is_admin"] = 1 if is_admin else 0
		_set_role(email, "Desk Admin", bool(is_admin))

	if disabled_apps is not None:
		if isinstance(disabled_apps, str):
			disabled_apps = json.loads(disabled_apps or "[]")
		values["disabled_apps"] = json.dumps([app for app in disabled_apps if app in APP_IDS])

	if drive_quota_mb is not None:
		values["drive_quota_mb"] = cint(drive_quota_mb)
		_set_drive_quota(email, cint(drive_quota_mb))

	if mail_quota_mb is not None:
		values["mail_quota_mb"] = cint(mail_quota_mb)
		mailbox = _mail_accounts().get((frappe.db.get_value("User", email, "email") or "").lower())
		if mailbox:
			_set_mailbox_quota(mailbox["id"], cint(mail_quota_mb))

	if notes is not None:
		values["notes"] = notes

	if password and email != "Administrator":
		user = frappe.get_doc("User", email)
		user.new_password = password
		user.save(ignore_permissions=True)

	if values:
		_save_access(email, **values)

	return _row(email, _mail_accounts())


def send_sign_in_details(email: str, welcome_email: str | None = None) -> dict:
	"""Set a fresh temporary password and email it with the app link.

	A resend is a new password, not the old one: nobody can look up a stored
	plaintext password, so the new one is the only copy the email can carry.
	"""
	require_admin()

	if email == "Administrator":
		frappe.throw(_("The Administrator account cannot be mailed from here."))
	if not frappe.db.exists("User", email):
		frappe.throw(_("No such account: {0}").format(frappe.bold(email)))

	welcome_email = (welcome_email or "").strip().lower()
	if not welcome_email:
		frappe.throw(
			_("Enter the email address the sign-in details should go to (the person's existing address, e.g. their Gmail).")
		)
	validate_email_address(welcome_email, throw=True)

	password = frappe.generate_hash(length=16)
	user = frappe.get_doc("User", email)
	user.new_password = password
	user.save(ignore_permissions=True)

	full_name = frappe.db.get_value("User", email, "full_name") or email
	try:
		recipient = _send_welcome_details(email, full_name, password, welcome_email or None, is_reset=True)
	except Exception:
		# Keep the site's data consistent: the password stays as it was.
		frappe.db.rollback()
		raise
	return {"email": email, "recipient": recipient}


def delete_account(email: str, delete_files: bool = False) -> dict:
	require_admin()

	if email in ("Administrator", "Guest"):
		frappe.throw(_("This account cannot be deleted."))
	if email == frappe.session.user:
		frappe.throw(_("You cannot delete the account you are signed in with."))
	if not frappe.db.exists("User", email):
		frappe.throw(_("No such account: {0}").format(frappe.bold(email)))

	_assert_not_last_admin(email, False)

	user_email = frappe.db.get_value("User", email, "email") or email
	mailbox = _mail_accounts().get(user_email.lower())
	if mailbox:
		_delete_mailbox(mailbox["id"])

	# The mail app's rows point at the server account, so they go too.
	for doctype, filters in (
		("User Account", {"user": email}),
		("User Settings", {"user": email}),
		("Mail Signature", {"user": email}),
	):
		if not frappe.db.exists("DocType", doctype):
			continue
		for name in frappe.get_all(doctype, filters=filters, pluck="name"):
			frappe.delete_doc(doctype, name, ignore_permissions=True, force=1)

	if mailbox:
		for name in frappe.get_all("JMAP Account", filters={"account_id": mailbox["id"]}, pluck="name"):
			frappe.delete_doc("JMAP Account", name, ignore_permissions=True, force=1)

	if delete_files:
		for name in frappe.get_all("File", filters={"owner": email}, pluck="name"):
			frappe.delete_doc("File", name, ignore_permissions=True, force=1)

	# Connected mail accounts (Gmail, Yahoo, Outlook, ...) go with the desk account.
	try:
		from suite.mail.api.connected import ACCOUNT as CONNECTED, MESSAGE as CONNECTED_MESSAGE

		for name in frappe.get_all(CONNECTED, filters={"user": email}, pluck="name"):
			for message in frappe.get_all(CONNECTED_MESSAGE, filters={"account": name}, pluck="name"):
				frappe.delete_doc(CONNECTED_MESSAGE, message, ignore_permissions=True, force=1)
			frappe.delete_doc(CONNECTED, name, ignore_permissions=True, force=1)
	except Exception:
		frappe.log_error(title=f"Desk admin: could not remove connected mail for {email}")

	for doctype in (ACCESS, "Drive Settings"):
		if name := frappe.db.get_value(doctype, {"user": email}):
			frappe.delete_doc(doctype, name, ignore_permissions=True, force=1)

	frappe.delete_doc("User", email, ignore_permissions=True, force=1)
	return {"deleted": email}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def _mirror_mail_lock(email: str, enabled: bool) -> None:
	"""A disabled desk account should not keep a working mailbox.

	Locking revokes the mailbox credential; enabling issues a fresh one and
	puts it back in User Settings, so mail carries on where it left off.
	"""
	if not mail_configured():
		return
	address = (frappe.db.get_value("User", email, "email") or "").lower()
	mailbox = _mail_accounts().get(address)
	if not mailbox:
		return

	if enabled:
		password = frappe.generate_hash(length=24)
		_set_mailbox_password(mailbox["id"], password)
		if settings := frappe.db.get_value("User Settings", {"user": email}):
			frappe.db.set_value("User Settings", settings, "app_password", password)
		_save_access(email, mail_disabled=0)
	else:
		_lock_mailbox(mailbox["id"])
		_save_access(email, mail_disabled=1)


def _set_role(user: str, role: str, enabled: bool) -> None:
	doc = frappe.get_doc("User", user)
	current = {row.role for row in doc.roles}
	if enabled and role not in current:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(
				ignore_permissions=True
			)
		doc.append("roles", {"role": role})
		doc.save(ignore_permissions=True)
	elif not enabled and role in current:
		doc.set("roles", [{"role": row.role} for row in doc.roles if row.role != role])
		doc.save(ignore_permissions=True)


def _assert_not_last_admin(email: str, making_admin: bool | None) -> None:
	"""Never strand the workspace without anyone who can open the console."""
	if making_admin:
		return
	if not frappe.db.get_value(ACCESS, {"user": email}, "is_admin"):
		return
	others = frappe.db.count(ACCESS, {"is_admin": 1, "user": ["!=", email]})
	if not others:
		frappe.throw(_("This is the last Desk Admin. Give another account admin rights first."))
