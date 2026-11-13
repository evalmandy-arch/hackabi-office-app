"""Connected mail accounts: Gmail, Yahoo, Outlook and any IMAP/SMTP provider.

The desk mailbox lives on the workspace mail server (Stalwart). Most people
also have mailboxes elsewhere, so this module lets each desk account attach
those other mailboxes and read and send from them without leaving Home Office.

Design
------
* Settings live in the runtime DocType ``Connected Mail Account``. The
  password (or OAuth2 refresh token, for providers that have retired basic
  auth) is stored in a Frappe ``Password`` field, so it is encrypted with the
  site key and never printed.
* Headers are copied into ``Connected Message`` by a sync, so the list is
  instant and searchable. Bodies are fetched from the provider on open and
  are never copied.
* Sending goes out over the provider's own SMTP, from the provider's own
  address. When the provider accepts the message it is appended to that
  account's Sent folder, exactly as if it had been sent by its own client.
* Everything is scoped to the signed-in account. A desk admin may list the
  accounts but not read their credentials or mail.

Gmail and Yahoo work with an app password. Outlook (Microsoft) retired
password auth for IMAP/SMTP; those accounts need OAuth2, so the fields for a
refresh token are there too. The refresh token exchange happens here, never in
the browser.
"""

from __future__ import annotations

import base64
import json
import re
from datetime import datetime
from email import policy
from email.message import EmailMessage, Message
from email.utils import getaddresses, make_msgid, parsedate_to_datetime
from typing import Any

import frappe
import requests
from frappe import _
from frappe.utils import cint, get_datetime, now_datetime

ACCOUNT = "Connected Mail Account"
MESSAGE = "Connected Message"
SENT_FOLDER_CANDIDATES = ("Sent", "Sent Items", "Sent Mail", "[Gmail]/Sent Mail", "INBOX.Sent")
SEARCH_SNIPPET = 220
MAX_SYNC_HEADERS = 300
PAGE_SIZE = 40


# --------------------------------------------------------------------------- #
# Schema (created on first use, like Rooms)
# --------------------------------------------------------------------------- #

def _create_doctype(payload: dict) -> None:
	"""Create a runtime DocType unless it is already there.

	Checking each DocType on its own matters: an earlier version returned
	early on the account table, so a half-created pair never healed.
	"""
	if frappe.db.exists("DocType", payload["name"]):
		return
	frappe.get_doc(payload).insert(ignore_permissions=True)


def ensure_schema() -> None:
	_create_doctype(
		{
			"doctype": "DocType",
			"name": ACCOUNT,
			"module": "Suite Core",
			"custom": 1,
			"istable": 0,
			"editable_grid": 1,
			"autoname": "hash",
			"naming_rule": "Random",
			"track_changes": 0,
			"index_web_pages_for_search": 0,
			"fields": [
				{
					"fieldname": "user",
					"label": "Desk Account",
					"fieldtype": "Link",
					"options": "User",
					"reqd": 1,
					"in_list_view": 1,
				},
				{
					"fieldname": "label",
					"label": "Name",
					"fieldtype": "Data",
					"reqd": 1,
					"in_list_view": 1,
				},
				{"fieldname": "provider", "label": "Provider", "fieldtype": "Select",
				 "options": "gmail\nyahoo\noutlook\nwebmail\ncustom", "default": "webmail",
				 "in_list_view": 1},
				{"fieldname": "email_address", "label": "Email Address", "fieldtype": "Data", "reqd": 1},
				{"fieldname": "display_name", "label": "Display Name", "fieldtype": "Data"},
				{"fieldname": "username", "label": "Username", "fieldtype": "Data"},
				{"fieldname": "password", "label": "App Password", "fieldtype": "Password"},
				{"fieldtype": "Section Break", "label": "IMAP (incoming)"},
				{"fieldname": "imap_host", "label": "Host", "fieldtype": "Data", "reqd": 1},
				{"fieldname": "imap_port", "label": "Port", "fieldtype": "Int", "default": "993"},
				{"fieldname": "imap_ssl", "label": "SSL/TLS", "fieldtype": "Check", "default": "1"},
				{"fieldtype": "Column Break"},
				{"fieldname": "smtp_host", "label": "SMTP Host", "fieldtype": "Data", "reqd": 1},
				{"fieldname": "smtp_port", "label": "SMTP Port", "fieldtype": "Int", "default": "465"},
				{"fieldname": "smtp_ssl", "label": "SSL/TLS", "fieldtype": "Check", "default": "1"},
				{"fieldtype": "Section Break", "label": "OAuth2 (only if the provider requires it)"},
				{"fieldname": "oauth2", "label": "Use OAuth2", "fieldtype": "Check", "default": "0"},
				{"fieldname": "oauth_client_id", "label": "Client ID", "fieldtype": "Data"},
				{"fieldname": "oauth_client_secret", "label": "Client Secret", "fieldtype": "Password"},
				{"fieldname": "oauth_refresh_token", "label": "Refresh Token", "fieldtype": "Password"},
				{"fieldtype": "Section Break", "label": "Sync"},
				{"fieldname": "sync_folders", "label": "Folders to Sync", "fieldtype": "Small Text",
				 "default": '["INBOX"]',
				 "description": "JSON list. INBOX is the default; add 'Sent', '[Gmail]/All Mail' and so on as you need them."},
				{"fieldname": "enabled", "label": "Enabled", "fieldtype": "Check", "default": "1"},
				{"fieldname": "auto_sync", "label": "Sync Automatically", "fieldtype": "Check", "default": "1"},
				{"fieldname": "last_sync", "label": "Last Synced", "fieldtype": "Datetime", "read_only": 1},
				{"fieldname": "message_count", "label": "Messages Cached", "fieldtype": "Int", "read_only": 1},
				{"fieldname": "last_error", "label": "Last Error", "fieldtype": "Small Text", "read_only": 1},
				{"fieldname": "notes", "label": "Notes", "fieldtype": "Small Text"},
			],
			"permissions": [
				{"role": "System Manager", "read": 1, "write": 1, "create": 1, "delete": 1}
			],
		}
	)

	_create_doctype(
		{
			"doctype": "DocType",
			"name": MESSAGE,
			"module": "Suite Core",
			"custom": 1,
			"istable": 0,
			"editable_grid": 1,
			"autoname": "hash",
			"naming_rule": "Random",
			"track_changes": 0,
			"index_web_pages_for_search": 0,
			"sort_field": "date",
			"sort_order": "DESC",
			"fields": [
				{"fieldname": "account", "label": "Account", "fieldtype": "Link",
				 "options": ACCOUNT, "reqd": 1, "in_list_view": 1},
				{"fieldname": "folder", "label": "Folder", "fieldtype": "Data", "reqd": 1,
				 "in_list_view": 1},
				{"fieldname": "uid", "label": "UID", "fieldtype": "Int", "reqd": 1},
				{"fieldname": "message_id", "label": "Message-ID", "fieldtype": "Data"},
				{"fieldname": "in_reply_to", "label": "In-Reply-To", "fieldtype": "Data"},
				{"fieldname": "references", "label": "References", "fieldtype": "Small Text"},
				{"fieldname": "from_name", "label": "From Name", "fieldtype": "Data"},
				{"fieldname": "from_address", "label": "From", "fieldtype": "Data", "in_list_view": 1},
				{"fieldname": "to_addresses", "label": "To", "fieldtype": "Small Text"},
				{"fieldname": "subject", "label": "Subject", "fieldtype": "Data", "in_list_view": 1},
				{"fieldname": "snippet", "label": "Preview", "fieldtype": "Small Text"},
				{"fieldname": "date", "label": "Date", "fieldtype": "Datetime", "in_list_view": 1},
				{"fieldname": "msg_flags", "label": "Flags", "fieldtype": "Small Text"},
				{"fieldname": "size", "label": "Size", "fieldtype": "Int"},
			],
			"permissions": [
				{"role": "System Manager", "read": 1, "write": 1, "create": 1, "delete": 1}
			],
		}
	)

	try:
		frappe.db.add_index(MESSAGE, ["account", "folder", "uid"], "connected_message_account_folder_uid", unique=1)
	except Exception:
		frappe.log_error(title="Connected message index could not be created")
	frappe.db.commit()


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #

def _owned(name: str):
	ensure_schema()
	doc = frappe.get_doc(ACCOUNT, name)
	if doc.user != frappe.session.user:
		frappe.throw(_("That connected account belongs to someone else."), frappe.PermissionError)
	return doc


def _password(doc, field: str):
	try:
		return doc.get_password(field)
	except Exception:
		return doc.get(field)


def _settings_from_doc(doc) -> dict[str, Any]:
	return {
		"label": doc.label,
		"provider": doc.provider,
		"email_address": doc.email_address,
		"display_name": doc.display_name,
		"username": doc.username or doc.email_address,
		"password": _password(doc, "password"),
		"imap_host": doc.imap_host,
		"imap_port": cint(doc.imap_port) or 993,
		"imap_ssl": bool(cint(doc.imap_ssl)),
		"smtp_host": doc.smtp_host,
		"smtp_port": cint(doc.smtp_port) or 465,
		"smtp_ssl": bool(cint(doc.smtp_ssl)),
		"oauth2": bool(cint(doc.oauth2)),
		"oauth_client_id": doc.oauth_client_id,
		"oauth_client_secret": _password(doc, "oauth_client_secret"),
		"oauth_refresh_token": _password(doc, "oauth_refresh_token"),
	}


def _oauth_token(settings: dict[str, Any]) -> str:
	"""Exchange a refresh token for an access token."""
	provider = settings.get("provider")
	endpoints = {
		"gmail": "https://oauth2.googleapis.com/token",
		"outlook": "https://login.microsoftonline.com/common/oauth2/v2.0/token",
		"yahoo": "https://api.login.yahoo.com/oauth2/get_token",
	}
	url = endpoints.get(provider) or endpoints["gmail"]
	body = {
		"grant_type": "refresh_token",
		"refresh_token": settings.get("oauth_refresh_token"),
		"client_id": settings.get("oauth_client_id"),
		"client_secret": settings.get("oauth_client_secret") or "",
	}
	response = requests.post(url, data=body, timeout=30)
	data = response.json() if response.content else {}
	if not response.ok or "access_token" not in data:
		reason = data.get("error_description") or data.get("error") or response.reason
		frappe.throw(_("The provider did not accept the OAuth2 refresh token: {0}").format(reason))
	return data["access_token"]


def _xoauth2(settings: dict[str, Any], access_token: str) -> bytes:
	user = settings["username"]
	payload = f"user={user}\x01auth=Bearer {access_token}\x01\x01"
	return base64.b64encode(payload.encode()).decode().encode()


def _connect_imap(settings: dict[str, Any]):
	import imaplib

	host, port = settings["imap_host"], settings["imap_port"]
	if settings["imap_ssl"]:
		connection = imaplib.IMAP4_SSL(host, port, timeout=30)
	else:
		connection = imaplib.IMAP4(host, port, timeout=30)
		connection.starttls()

	if settings["oauth2"]:
		token = _oauth_token(settings)
		connection.authenticate("XOAUTH2", lambda challenge: _xoauth2(settings, token))
	else:
		connection.login(settings["username"], settings["password"] or "")
	return connection


def _connect_smtp(settings: dict[str, Any]):
	import smtplib

	host, port = settings["smtp_host"], settings["smtp_port"]
	if settings["smtp_ssl"]:
		server = smtplib.SMTP_SSL(host, port, timeout=30)
	else:
		server = smtplib.SMTP(host, port, timeout=30)
		server.starttls()
	server.ehlo()

	if settings["oauth2"]:
		token = _oauth_token(settings)
		code, response = server.docmd("AUTH", f"XOAUTH2 {_xoauth2(settings, token).decode()}")
		if code not in (235, 334):
			frappe.throw(_("The mail server refused the sign-in: {0}").format(response))
	else:
		server.login(settings["username"], settings["password"] or "")
	return server


def _parse_address(header_value: str) -> tuple[str, str]:
	names, addresses = [], []
	for name, address in getaddresses([header_value or ""]):
		if address:
			addresses.append(address)
			if name:
				names.append(name)
	return (names[0] if names else ""), ", ".join(addresses)


def _parse_date(header_value: str):
	try:
		parsed = parsedate_to_datetime(header_value) if header_value else None
	except (TypeError, ValueError, OverflowError):
		parsed = None
	if parsed is None:
		return now_datetime()
	return parsed.replace(tzinfo=None) if parsed.tzinfo else parsed


def _extract_body(message: Message) -> tuple[str, str, list[dict]]:
	html, text, attachments = "", "", []
	if message.is_multipart():
		for part in message.walk():
			content_type = (part.get_content_type() or "").lower()
			disposition = (part.get_content_disposition() or "").lower()
			if content_type in ("text/html", "text/plain") and disposition != "attachment":
				payload = part.get_payload(decode=True)
				if not payload:
					continue
				encoding = part.get_content_charset("utf-8") or "utf-8"
				try:
					content = payload.decode(encoding, errors="replace")
				except LookupError:
					content = payload.decode("utf-8", errors="replace")
				if content_type == "text/html":
					html = html or content
				else:
					text = text or content
			elif disposition == "attachment" or part.get_filename():
				payload = part.get_payload(decode=True)
				attachments.append(
					{
						"name": part.get_filename() or "attachment",
						"mime": content_type or "application/octet-stream",
						"size": len(payload or b""),
					}
				)
	else:
		payload = message.get_payload(decode=True)
		if payload:
			try:
				content = payload.decode(message.get_content_charset("utf-8") or "utf-8", errors="replace")
			except LookupError:
				content = payload.decode("utf-8", errors="replace")
			if (message.get_content_type() or "").lower() == "text/html":
				html = content
			else:
				text = content

	if not text and html:
		text = re.sub(r"<[^>]+>", " ", html)
		text = re.sub(r"\s+", " ", text).strip()

	return html, text, attachments


def _snippet(text: str) -> str:
	text = re.sub(r"\s+", " ", text or "").strip()
	return text[:SEARCH_SNIPPET]


def _flags(raw: list[bytes]) -> list[str]:
	text = " ".join((flag or b"").decode(errors="ignore") if isinstance(flag, bytes) else str(flag) for flag in (raw or []))
	found = []
	if "\\Seen" in text or "\\Seen".lower() in text.lower():
		found.append("seen")
	if "\\Flagged" in text or "\\Flagged".lower() in text.lower():
		found.append("flagged")
	return found


def _message_row(doc) -> dict:
	flags = json.loads(doc.get("msg_flags") or "[]")
	return {
		"name": doc.name,
		"account": doc.account,
		"folder": doc.folder,
		"uid": doc.uid,
		"from_name": doc.from_name,
		"from_address": doc.from_address,
		"to_addresses": doc.to_addresses,
		"subject": doc.subject,
		"snippet": doc.snippet,
		"date": doc.date,
		"size": doc.size,
		"seen": "seen" in flags,
		"flagged": "flagged" in flags,
	}


def _error_text(error: Exception) -> str:
	message = str(getattr(error, "args", [error])[0] if getattr(error, "args", None) else error)
	message = re.sub(r"\\r?\\n", " ", message or "").strip()
	return (message or error.__class__.__name__)[:400]


# --------------------------------------------------------------------------- #
# Whitelisted API
# --------------------------------------------------------------------------- #

@frappe.whitelist()
def presets() -> list[dict]:
	"""Provider settings offered by the add-account dialog."""
	return [
		{
			"id": "gmail",
			"name": "Gmail",
			"imap_host": "imap.gmail.com",
			"imap_port": 993,
			"imap_ssl": True,
			"smtp_host": "smtp.gmail.com",
			"smtp_port": 465,
			"smtp_ssl": True,
			"help": _(
				"Turn on 2-step verification, then use an App Password. IMAP and sending must both be enabled in Gmail settings."
			),
			"needs_app_password": True,
		},
		{
			"id": "yahoo",
			"name": "Yahoo Mail",
			"imap_host": "imap.mail.yahoo.com",
			"imap_port": 993,
			"imap_ssl": True,
			"smtp_host": "smtp.mail.yahoo.com",
			"smtp_port": 465,
			"smtp_ssl": True,
			"help": _(
				"Turn on 2-step verification, then generate an App Password under Account Security."
			),
			"needs_app_password": True,
		},
		{
			"id": "outlook",
			"name": "Outlook / Microsoft 365",
			"imap_host": "outlook.office365.com",
			"imap_port": 993,
			"imap_ssl": True,
			"smtp_host": "smtp.office365.com",
			"smtp_port": 587,
			"smtp_ssl": False,
			"help": _(
				"Microsoft no longer accepts passwords for IMAP/SMTP. Use OAuth2 (a refresh token from a registered Microsoft app) instead of a password."
			),
			"needs_oauth2": True,
		},
		{
			"id": "webmail",
			"name": _("Webmail (IMAP/SMTP)"),
			"imap_host": "",
			"imap_port": 993,
			"imap_ssl": True,
			"smtp_host": "",
			"smtp_port": 465,
			"smtp_ssl": True,
			"help": _(
				"Any provider with IMAP/SMTP: enter the host names from your provider's help pages. Port 993 with SSL for incoming, 465 or 587 for outgoing."
			),
			"needs_app_password": False,
		},
	]


@frappe.whitelist()
def list_accounts() -> list[dict]:
	ensure_schema()
	accounts = frappe.get_all(
		ACCOUNT,
		filters={"user": frappe.session.user},
		fields=[
			"name", "label", "provider", "email_address", "display_name",
			"enabled", "auto_sync", "last_sync", "last_error", "message_count",
			"imap_host", "imap_port", "smtp_host", "smtp_port",
		],
		order_by="creation asc",
	)
	return accounts


@frappe.whitelist()
def save_account(
	name: str | None = None,
	label: str = "",
	provider: str = "webmail",
	email_address: str = "",
	display_name: str = "",
	username: str = "",
	password: str | None = None,
	imap_host: str = "",
	imap_port: int | str = 993,
	imap_ssl: bool | int | str = 1,
	smtp_host: str = "",
	smtp_port: int | str = 465,
	smtp_ssl: bool | int | str = 1,
	oauth2: bool | int | str = 0,
	oauth_client_id: str = "",
	oauth_client_secret: str | None = None,
	oauth_refresh_token: str | None = None,
	sync_folders: str | list | None = None,
	auto_sync: bool | int | str = 1,
	enabled: bool | int | str = 1,
	notes: str = "",
) -> dict:
	ensure_schema()

	email_address = (email_address or "").strip().lower()
	from frappe.utils import validate_email_address

	validate_email_address(email_address, throw=True)
	if not (label or "").strip():
		frappe.throw(_("A name for this account is required."))
	if not (imap_host or "").strip() or not (smtp_host or "").strip():
		frappe.throw(_("The incoming (IMAP) and outgoing (SMTP) host names are required."))

	if name:
		doc = _owned(name)
		must_change = False
	else:
		doc = frappe.get_doc(
			{
				"doctype": ACCOUNT,
				"user": frappe.session.user,
			}
		)
		must_change = True

	doc.label = label.strip()
	doc.provider = provider if provider in ("gmail", "yahoo", "outlook", "webmail", "custom") else "webmail"
	doc.email_address = email_address
	doc.display_name = (display_name or "").strip()
	doc.username = (username or email_address).strip()
	doc.imap_host = imap_host.strip()
	doc.imap_port = cint(imap_port) or 993
	doc.imap_ssl = _truthy(imap_ssl)
	doc.smtp_host = smtp_host.strip()
	doc.smtp_port = cint(smtp_port) or 465
	doc.smtp_ssl = _truthy(smtp_ssl)
	doc.oauth2 = _truthy(oauth2)
	doc.oauth_client_id = (oauth_client_id or "").strip()
	doc.auto_sync = _truthy(auto_sync)
	doc.enabled = _truthy(enabled)
	doc.notes = notes or ""
	doc.sync_folders = _folders(sync_folders)

	# A blank password on update means "keep the stored one".
	if password:
		doc.password = password
	elif must_change and not doc.oauth2:
		frappe.throw(_("A password or an app password is required."))
	if oauth_client_secret:
		doc.oauth_client_secret = oauth_client_secret
	if oauth_refresh_token:
		doc.oauth_refresh_token = oauth_refresh_token

	validate = test_account_settings(_settings_from_doc(doc))
	if not validate["ok"]:
		frappe.throw(_("Could not sign in to {0}: {1}").format(doc.email_address, validate["error"]))

	if name:
		doc.save(ignore_permissions=True)
	else:
		doc.insert(ignore_permissions=True)
	doc.db_set("last_error", "")

	# The mailbox check already passed above; a slow first sync must not roll
	# back the saved account, so sync is best-effort here.
	try:
		_sync_account(doc, limit=25)
		doc.db_set("last_sync", now_datetime())
		doc.db_set("last_error", "")
	except Exception as error:
		doc.db_set("last_error", _error_text(error))

	frappe.db.commit()
	return _account_row(doc)


@frappe.whitelist()
def test_account_settings(settings: dict | str | None = None, **kwargs) -> dict:
	"""Connect once, without saving, and report exactly what failed."""
	db_settings = _coalesce_settings(settings, kwargs)
	try:
		_test_connection(db_settings)
		return {"ok": True}
	except Exception as error:
		return {"ok": False, "error": _error_text(error)}


def _coalesce_settings(settings, kwargs) -> dict[str, Any]:
	if isinstance(settings, str):
		settings = json.loads(settings or "{}")
	merged = dict(settings or {})
	merged.update({k: v for k, v in (kwargs or {}).items() if v not in (None, "")})
	defaults = {
		"provider": "webmail",
		"username": merged.get("email_address", ""),
		"imap_port": 993,
		"smtp_port": 465,
		"imap_ssl": True,
		"smtp_ssl": True,
		"oauth2": False,
	}
	for key, value in defaults.items():
		merged.setdefault(key, value)
	merged["imap_port"] = cint(merged.get("imap_port")) or 993
	merged["smtp_port"] = cint(merged.get("smtp_port")) or 465
	merged["imap_ssl"] = _truthy(merged.get("imap_ssl", True))
	merged["smtp_ssl"] = _truthy(merged.get("smtp_ssl", True))
	merged["oauth2"] = _truthy(merged.get("oauth2", False))
	return merged


def _test_connection(settings: dict[str, Any]) -> None:
	imap = _connect_imap(settings)
	try:
		imap.select("INBOX", readonly=True)
	finally:
		try:
			imap.logout()
		except Exception:
			pass

	smtp = _connect_smtp(settings)
	try:
		smtp.noop()
	finally:
		try:
			smtp.quit()
		except Exception:
			pass


@frappe.whitelist()
def test_account(name: str) -> dict:
	doc = _owned(name)
	try:
		_test_connection(_settings_from_doc(doc))
		doc.db_set("last_error", "")
		return {"ok": True}
	except Exception as error:
		message = _error_text(error)
		doc.db_set("last_error", message)
		return {"ok": False, "error": message}


def _folder_name(line) -> str:
	"""The mailbox part of an IMAP LIST response."""
	text = (line or b"").decode(errors="ignore") if isinstance(line, bytes) else str(line)
	match = re.match(r"^\([^)]*\)\s+(?:\"[^\"]*\"|NIL)\s+(.+)$", text.strip())
	if not match:
		return ""
	name = match.group(1).strip()
	if name.startswith('"') and name.endswith('"'):
		name = name[1:-1]
	return name


@frappe.whitelist()
def list_folders(name: str) -> list[str]:
	doc = _owned(name)
	settings = _settings_from_doc(doc)
	connection = _connect_imap(settings)
	try:
		status, rows = connection.list()
		folders = []
		for row in rows or []:
			folder = _folder_name(row)
			if folder and not folder.endswith("/"):
				folders.append(folder)
		return sorted(set(folders))
	finally:
		try:
			connection.logout()
		except Exception:
			pass


@frappe.whitelist()
def sync(name: str) -> dict:
	doc = _owned(name)
	try:
		count = _sync_account(doc)
		doc.db_set("last_sync", now_datetime())
		doc.db_set("last_error", "")
		return {"ok": True, "synced": count}
	except Exception as error:
		message = _error_text(error)
		doc.db_set("last_error", message)
		frappe.throw(_("Could not sync: {0}").format(message))


def _sync_account(doc, limit: int | None = None) -> int:
	settings = _settings_from_doc(doc)
	connection = _connect_imap(settings)
	total = 0
	try:
		for folder in _folders_list(doc.sync_folders):
			try:
				status, _ = connection.select(_quote(folder), readonly=True)
				if status != "OK":
					continue
			except Exception:
				continue

			stype, data = connection.uid("SEARCH", None, "ALL")
			if stype != "OK" or not data or not data[0]:
				continue
			uids = [int(uid) for uid in data[0].split()]
			have = {
				row.uid
				for row in frappe.get_all(
					MESSAGE,
					filters={"account": doc.name, "folder": folder},
					fields=["uid"],
				)
			}
			take = limit or MAX_SYNC_HEADERS
			fresh = [uid for uid in uids if uid not in have][-take:]
			if not fresh:
				continue

			for start in range(0, len(fresh), 100):
				batch = fresh[start : start + 100]
				total += _fetch_headers(connection, doc, folder, batch)

		doc.db_set("message_count", frappe.db.count(MESSAGE, {"account": doc.name}), update_modified=False)
		frappe.db.commit()
	finally:
		try:
			connection.logout()
		except Exception:
			pass

	return total


def _quote(folder: str) -> str:
	folder = folder or ""
	if '"' not in folder:
		return f'"{folder}"'
	return folder


def _fetch_headers(connection, doc, folder: str, uids: list[int]) -> int:
	import email

	fetch = f"{','.join(str(uid) for uid in uids)}"
	status, rows = connection.uid(
		"FETCH",
		fetch,
		"(BODY.PEEK[HEADER.FIELDS (FROM TO CC SUBJECT DATE MESSAGE-ID IN-REPLY-TO REFERENCES)] RFC822.SIZE FLAGS)",
	)
	if status != "OK" or not rows:
		return 0

	created = 0
	for row in rows:
		if not isinstance(row, tuple) or not row[0]:
			continue
		meta = (row[0].decode(errors="ignore") if isinstance(row[0], bytes) else str(row[0])) or ""
		uid_match = re.search(r"UID (\d+)", meta)
		if not uid_match:
			continue
		uid = int(uid_match.group(1))

		raw = row[1] if len(row) > 1 else b""
		if isinstance(raw, str):
			raw = raw.encode()
		message = email.message_from_bytes(raw or b"", policy=policy.default)

		from_name, from_address = _parse_address(message.get("From", ""))
		_, to_addresses = _parse_address(", ".join([message.get("To", ""), message.get("Cc", "")]))

		size_match = re.search(r"RFC822.SIZE (\d+)", meta)
		flags_match = re.findall(r"\\[A-Za-z]+", meta)

		values = {
			"account": doc.name,
			"folder": folder,
			"uid": uid,
			"message_id": (message.get("Message-ID") or "").strip(),
			"in_reply_to": (message.get("In-Reply-To") or "").strip(),
			"references": (message.get("References") or "").strip(),
			"from_name": from_name,
			"from_address": from_address,
			"to_addresses": to_addresses,
			"subject": _header(message.get("Subject") or "") or "(no subject)",
			"snippet": "",
			"date": _parse_date(message.get("Date") or ""),
			"msg_flags": json.dumps(_flags(flags_match)),
			"size": cint(size_match.group(1) if size_match else 0),
		}

		_upsert_message(values)
		created += 1

	return created


def _upsert_message(values: dict[str, Any]) -> None:
	existing = frappe.db.get_value(
		MESSAGE,
		{"account": values["account"], "folder": values["folder"], "uid": values["uid"]},
		"name",
	)
	if existing:
		frappe.db.set_value(MESSAGE, existing, values, update_modified=True)
		return
	frappe.get_doc({"doctype": MESSAGE, **values}).insert(ignore_permissions=True)


def _header(value) -> str:
	if hasattr(value, "defects"):
		try:
			value = str(value)
		except Exception:
			value = ""
	header = str(value or "").strip()
	try:
		from email.header import decode_header

		parts = []
		for text, encoding in decode_header(header):
			if isinstance(text, bytes):
				try:
					parts.append(text.decode(encoding or "utf-8", errors="replace"))
				except LookupError:
					parts.append(text.decode("utf-8", errors="replace"))
			else:
				parts.append(text)
		return "".join(parts).strip()
	except Exception:
		return header


def _folders_list(value) -> list[str]:
	"""The folders to sync, as a real list.

	``sync_folders`` is stored as JSON text, but the sync loop needs a list -
	iterating the stored string would walk it character by character.
	"""
	if isinstance(value, list):
		folders = [str(folder).strip() for folder in value if str(folder).strip()]
	elif isinstance(value, str):
		try:
			loaded = json.loads(value)
		except Exception:
			loaded = None
		if isinstance(loaded, list):
			folders = [str(folder).strip() for folder in loaded if str(folder).strip()]
		else:
			folders = [folder.strip() for folder in value.splitlines() if folder.strip()]
	else:
		folders = []
	return folders or ["INBOX"]


def _folders(value) -> str:
	return json.dumps(_folders_list(value))


def _truthy(value) -> int:
	if isinstance(value, str):
		return int(value.strip().lower() in ("1", "true", "yes", "on"))
	return 1 if value else 0


def _account_row(doc) -> dict:
	return {
		"name": doc.name,
		"label": doc.label,
		"provider": doc.provider,
		"email_address": doc.email_address,
		"display_name": doc.display_name,
		"enabled": bool(cint(doc.enabled)),
		"auto_sync": bool(cint(doc.auto_sync)),
		"last_sync": doc.last_sync,
		"last_error": doc.last_error,
		"message_count": cint(doc.message_count),
	}


@frappe.whitelist()
def delete_account(name: str) -> dict:
	doc = _owned(name)
	for row in frappe.get_all(MESSAGE, filters={"account": doc.name}, pluck="name"):
		frappe.delete_doc(MESSAGE, row, ignore_permissions=True, force=1)
	frappe.delete_doc(ACCOUNT, doc.name, ignore_permissions=True, force=1)
	return {"deleted": name}


@frappe.whitelist()
def toggle_enabled(name: str, enabled: bool | int | str = 1) -> dict:
	doc = _owned(name)
	doc.enabled = _truthy(enabled)
	doc.save(ignore_permissions=True)
	return _account_row(doc)


@frappe.whitelist()
def list_messages(
	account: str,
	folder: str = "INBOX",
	page: int | str = 1,
	search: str = "",
) -> dict:
	doc = _owned(account)
	ensure_schema()
	page = max(1, cint(page))
	offset = (page - 1) * PAGE_SIZE

	filters: dict[str, Any] = {"account": doc.name, "folder": folder}
	if search:
		like = f"%{search}%"
		rows = frappe.get_all(
			MESSAGE,
			filters={"account": doc.name, "folder": folder},
			or_filters=[
				["subject", "like", like],
				["from_address", "like", like],
				["from_name", "like", like],
				["snippet", "like", like],
				["to_addresses", "like", like],
			],
			fields=[
				"name", "subject", "from_name", "from_address", "to_addresses",
				"snippet", "date", "size", "msg_flags", "uid",
			],
			order_by="date desc",
			start=offset,
			page_length=PAGE_SIZE,
		)
	else:
		rows = frappe.get_all(
			MESSAGE,
			filters=filters,
			fields=[
				"name", "subject", "from_name", "from_address", "to_addresses",
				"snippet", "date", "size", "msg_flags", "uid",
			],
			order_by="date desc",
			start=offset,
			page_length=PAGE_SIZE,
		)

	try:
		total = frappe.db.count(MESSAGE, filters)
	except Exception:
		total = len(rows)
	return {
		"page": page,
		"page_size": PAGE_SIZE,
		"total": total,
		"items": [
			_message_row(
				frappe._dict(
					{
						**row,
						"account": doc.name,
						"folder": folder,
						"uid": row["uid"],
						"to_addresses": row["to_addresses"],
					}
				)
			)
			for row in rows
		],
	}


@frappe.whitelist()
def get_message(account: str, folder: str, uid: int | str, mark_seen: bool | int | str = 1) -> dict:
	doc = _owned(account)
	settings = _settings_from_doc(doc)
	uid = cint(uid)
	connection = _connect_imap(settings)
	try:
		status, _ = connection.select(_quote(folder), readonly=False)
		if status != "OK":
			frappe.throw(_("That folder could not be opened."))

		status, rows = connection.uid("FETCH", str(uid), "(BODY.PEEK[] FLAGS)")
		if status != "OK" or not rows:
			frappe.throw(_("That message could not be loaded from the mail server."))

		raw, flags = b"", []
		for row in rows:
			if isinstance(row, tuple):
				raw = row[1] or b""
				meta = (row[0].decode(errors="ignore") if isinstance(row[0], bytes) else str(row[0])) or ""
				flags = _flags(re.findall(r"\\[A-Za-z]+", meta))

		import email

		message = email.message_from_bytes(raw, policy=policy.default)
		header = {
			"subject": _header(message.get("Subject") or "") or "(no subject)",
			"from_name": _parse_address(message.get("From", ""))[0],
			"from_address": _parse_address(message.get("From", ""))[1],
			"to": [{"email": address, "name": name} for name, address in getaddresses([message.get("To", "")]) if address],
			"cc": [{"email": address, "name": name} for name, address in getaddresses([message.get("Cc", "")]) if address],
			"date": _parse_date(message.get("Date") or ""),
			"message_id": (message.get("Message-ID") or "").strip(),
		}
		html, text, attachments = _extract_body(message)

		if _truthy(mark_seen):
			try:
				connection.uid("STORE", str(uid), "+FLAGS", "(\\Seen)")
				_mark(doc.name, folder, uid, "seen", True)
			except Exception:
				pass

		return {
			"account": doc.name,
			"folder": folder,
			"uid": uid,
			"headers": header,
			"html": html,
			"text": text,
			"attachments": attachments,
			"account_email": doc.email_address,
			"account_label": doc.label,
		}
	finally:
		try:
			connection.logout()
		except Exception:
			pass


def _mark(account: str, folder: str, uid: int, flag: str, enabled: bool) -> None:
	name, flags = frappe.db.get_value(
		MESSAGE,
		{"account": account, "folder": folder, "uid": uid},
		["name", "msg_flags"],
	) or (None, None)
	if not name:
		return
	current = set(json.loads(flags or "[]"))
	if enabled:
		current.add(flag)
	else:
		current.discard(flag)
	frappe.db.set_value(MESSAGE, name, "msg_flags", json.dumps(sorted(current)))


@frappe.whitelist()
def set_flag(account: str, folder: str, uid: int | str, flag: str, enabled: bool | int | str) -> dict:
	doc = _owned(account)
	flag = (flag or "").lower()
	server_flag = {"seen": "\\Seen", "flagged": "\\Flagged"}.get(flag)
	if not server_flag:
		frappe.throw(_("Unknown flag: {0}").format(flag))
	enabled = _truthy(enabled)

	settings = _settings_from_doc(doc)
	connection = _connect_imap(settings)
	try:
		connection.select(_quote(folder), readonly=False)
		command = "+FLAGS" if enabled else "-FLAGS"
		connection.uid("STORE", str(cint(uid)), command, f"({server_flag})")
	finally:
		try:
			connection.logout()
		except Exception:
			pass

	_mark(doc.name, folder, cint(uid), flag, bool(enabled))
	return {"ok": True}


@frappe.whitelist()
def send(
	account: str,
	to: str,
	subject: str,
	html: str = "",
	text: str = "",
	cc: str = "",
	bcc: str = "",
	in_reply_to: str = "",
) -> dict:
	doc = _owned(account)
	settings = _settings_from_doc(doc)

	to_list = _addresses(to)
	cc_list = _addresses(cc)
	bcc_list = _addresses(bcc)

	if not to_list:
		frappe.throw(_("At least one recipient is required."))

	html = html or ""
	text = text or _strip_html(html)
	if not text.strip():
		frappe.throw(_("A message body is required."))

	message_id = make_msgid(domain=settings["email_address"].split("@")[-1])
	msg = EmailMessage()
	fromemail = settings["email_address"]
	from_email_name = settings.get("display_name") or doc.label
	msg["From"] = f"{from_email_name} <{fromemail}>" if from_email_name else fromemail
	msg["To"] = ", ".join(to_list)
	if cc_list:
		msg["Cc"] = ", ".join(cc_list)
	msg["Subject"] = subject or "(no subject)"
	msg["MIME-Version"] = "1.0"
	msg["Message-ID"] = message_id
	msg["Date"] = _rfc2822()
	if in_reply_to:
		msg["In-Reply-To"] = in_reply_to
		msg["References"] = in_reply_to

	msg.set_content(text)
	msg.add_alternative(html or f"<p>{_escape(text)}</p>", subtype="html")

	smtp = _connect_smtp(settings)
	recipients = to_list + cc_list + bcc_list
	try:
		smtp.send_message(msg, from_addr=fromemail, to_addrs=recipients)
	finally:
		try:
			smtp.quit()
		except Exception:
			pass

	_append_to_sent(doc, settings, msg)
	return {"ok": True, "message_id": message_id}


def _addresses(value: str) -> list[str]:
	from frappe.utils import validate_email_address

	candidates = re.split(r"[;,\n]+", value or "")
	addresses = []
	for candidate in candidates:
		candidate = candidate.strip()
		if not candidate:
			continue
		addresses.append(validate_email_address(candidate, throw=True))
	return addresses


def _append_to_sent(doc, settings: dict[str, Any], msg: EmailMessage) -> None:
	try:
		connection = _connect_imap(settings)
		try:
			status, rows = connection.list()
			names = [_folder_name(row) for row in rows or []]
			target = next(
				(name for name in names if name and name.lower() in SENT_FOLDER_CANDIDATES),
				next((name for name in names if name and "sent" in name.lower()), None),
			)
			if not target:
				return
			connection.append(target, "\\Seen", None, msg.as_bytes())
		finally:
			try:
				connection.logout()
			except Exception:
				pass
	except Exception as error:
		# The mail has already been accepted; failing to file a copy must not
		# turn a delivered message into an error the user sees.
		frappe.log_error(
			title="Connected account: could not append to Sent",
			message=_error_text(error),
		)


def _rfc2822() -> str:
	from email.utils import formatdate

	return formatdate(localtime=True)


def _escape(text: str) -> str:
	return (
		text.replace("&", "&amp;")
		.replace("<", "&lt;")
		.replace(">", "&gt;")
	)


def _strip_html(html: str) -> str:
	text = re.sub(r"<(br|/p|/div)\s*/?>", "\n", html or "", flags=re.IGNORECASE)
	text = re.sub(r"<[^>]+>", "", text)
	text = re.sub(r"&nbsp;", " ", text)
	text = re.sub(r"&amp;", "&", text)
	text = re.sub(r"&lt;", "<", text)
	text = re.sub(r"&gt;", ">", text)
	text = re.sub(r"&#39;", "'", text)
	text = re.sub(r"&quot;", '"', text)
	return re.sub(r"\n{3,}", "\n\n", text).strip()


@frappe.whitelist()
def sync_all_accounts() -> dict:
	"""Scheduler entry point: keep every enabled account's INBOX warm."""
	ensure_schema()
	results = []
	for row in frappe.get_all(
		ACCOUNT,
		filters={"enabled": 1, "auto_sync": 1},
		pluck="name",
	):
		try:
			doc = frappe.get_doc(ACCOUNT, row)
			count = _sync_account(doc)
			doc.db_set("last_sync", now_datetime(), update_modified=False)
			doc.db_set("last_error", "")
			results.append({"account": row, "synced": count})
		except Exception as error:
			frappe.log_error(title=f"Connected account sync failed for {row}")
			try:
				frappe.db.set_value(ACCOUNT, row, "last_error", _error_text(error))
			except Exception:
				pass
	return {"synced": results}

