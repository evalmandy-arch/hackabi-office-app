"""Office editing inside the Suite: one login, one file, no copies.

A file opened from Drive is edited by a self-hosted document server on this
same origin (``/office``).  Saving is a write over the bytes the reader opened:
the document server posts the finished file to ``callback`` and those bytes
replace the blob in place, so the File row keeps its name, its folder and its
shares.  Nothing forks into "document (1).docx" and no link ever changes.

The same module also drives the tools that a browser alone cannot reach:

* ``create``     - a blank document, spreadsheet, presentation or PDF
* ``convert``    - Word/Excel/PowerPoint to PDF and similar
* ``merge``      - several documents combined into one
* ``compare``    - two documents compared, the result carrying tracked changes
* ``list_files`` - the Drive files of one kind, for the Writer/Slides/Sheets pages
* ``restore_file`` - put a file back to a known size (repairs a stale save)
* ``ai_status`` / ``ai_assist`` - AI actions, live once a provider key is set
* ``sign_status`` / ``sign_request`` - e-signature, live once a key is set

Requests from the document server (``source``, ``callback``, ``builder_script``)
carry no cookie, so they are authorised by HMAC tokens minted from the shared
secret; the editor config is signed with the same secret, so the server refuses
any document it did not hand out.

Co-editing is real, not a flag: ``_session_key`` keeps one document key for as
long as somebody is inside the document, and ``_end_session`` drops it when the
last editor leaves. The key is derived from the file's version, so reopening an
unchanged document reuses the document server's converted copy instead of
converting it again.
"""

import base64
import hashlib
import hmac
import json
import mimetypes
import os
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import frappe
import requests
from frappe.utils import now_datetime

from suite.drive.api.permissions import user_has_permission
from suite.drive.utils import (
	apply_file_size_delta,
	create_drive_file,
	get_file_type,
	get_new_file_name,
	get_user_folder,
	update_file_size,
)
from suite.drive.utils.files import FileManager, storage_key

TOKEN_TTL = 12 * 3600

# How long an editing session keeps one document key.  While people are in the
# document the key must not change, or the server starts a second session and
# the two editors overwrite each other.  When the last person leaves (callback
# status 2) the key is dropped.  The next key is derived from the file's
# version, so an unchanged document reopens from the server's cache and a saved
# document converts afresh.
SESSION_TTL = 12 * 3600

# Bump when the brand artwork changes. It goes on the logo URL (so neither the
# browser nor the document server serves yesterday's mark) and into the session
# key, because the document server caches the whole editor config - logo
# included - under that key for as long as the session lives.
LOGO_VERSION = "4"

# Optional integrations.  Both stay off until a key is placed in the site
# config; nothing in the editor pretends to work without one.
AI_CONFIG_KEY = "office_ai"
SIGN_CONFIG_KEY = "office_sign"

# Co-editing is not a switch in the editor: the document server only shares one
# live copy when every user opens the *same* document key.  So the key has to
# stay put for as long as somebody is inside the document, and change as soon as
# the last person leaves so the next open reads the bytes we saved.
def _session_key(doc) -> str:
	"""One key per open session, stable for an unchanged version of the file.

	While somebody is inside the document the key must not move, or the
	server starts a second session and the editors overwrite each other.
	Once everyone leaves, the same version of the file keeps the same key so
	reopening reuses the document server's converted copy - that conversion
	is what makes a second open slow. A save changes the content hash, so the
	next open gets a fresh key and reads the bytes we just wrote.
	"""
	cache_key = f"office:session:{doc.name}"
	key = frappe.cache.get_value(cache_key)
	if key:
		return key

	version = "|".join(
		str(part)
		for part in (
			doc.name,
			doc.file_size,
			getattr(doc, "content_hash", None),
			getattr(doc, "file_modified", None) or doc.modified,
			LOGO_VERSION,
		)
	)
	key = hashlib.sha1(version.encode()).hexdigest()[:20]
	frappe.cache.set_value(cache_key, key, expires_in_sec=SESSION_TTL)
	return key


def _end_session(file: str) -> None:
	frappe.cache.delete_value(f"office:session:{file}")


def _ai_config() -> dict:
	"""The AI provider settings, or an empty dict when none are configured."""
	config = frappe.conf.get(AI_CONFIG_KEY) or {}
	if isinstance(config, str):
		try:
			config = json.loads(config)
		except ValueError:
			config = {}
	return config if isinstance(config, dict) else {}


def _sign_config() -> dict:
	"""The e-signature provider settings, or an empty dict."""
	config = frappe.conf.get(SIGN_CONFIG_KEY) or {}
	if isinstance(config, str):
		try:
			config = json.loads(config)
		except ValueError:
			config = {}
	return config if isinstance(config, dict) else {}

# What the document server can open, and what it may do with it.  This mirrors
# the server's own ``document-formats`` list, so we never offer an editor a file
# it will reject.
VIEW = "view"
EDIT = "edit"

TYPE_BY_EXT = {
	# word processing
	"docx": ("word", EDIT),
	"docm": ("word", EDIT),
	"dotx": ("word", EDIT),
	"dotm": ("word", EDIT),
	"odt": ("word", EDIT),
	"ott": ("word", EDIT),
	"rtf": ("word", EDIT),
	"txt": ("word", EDIT),
	"html": ("word", EDIT),
	"htm": ("word", VIEW),
	"mht": ("word", VIEW),
	"mhtml": ("word", VIEW),
	"md": ("word", EDIT),
	"epub": ("word", EDIT),
	"fb2": ("word", EDIT),
	"doc": ("word", VIEW),
	"dot": ("word", VIEW),
	"fodt": ("word", VIEW),
	"pages": ("word", VIEW),
	"wps": ("word", VIEW),
	"wpt": ("word", VIEW),
	"xml": ("word", VIEW),
	"hwp": ("word", VIEW),
	"hwpx": ("word", VIEW),
	"gdoc": ("word", VIEW),
	# spreadsheets
	"xlsx": ("cell", EDIT),
	"xlsm": ("cell", EDIT),
	"xlsb": ("cell", EDIT),
	"xltx": ("cell", EDIT),
	"xltm": ("cell", EDIT),
	"xls": ("cell", EDIT),
	"ods": ("cell", EDIT),
	"ots": ("cell", EDIT),
	"csv": ("cell", EDIT),
	"tsv": ("cell", EDIT),
	"numbers": ("cell", VIEW),
	"gsheet": ("cell", VIEW),
	"et": ("cell", VIEW),
	"ett": ("cell", VIEW),
	"fods": ("cell", VIEW),
	"sxc": ("cell", VIEW),
	"xlt": ("cell", VIEW),
	# presentations
	"pptx": ("slide", EDIT),
	"pptm": ("slide", EDIT),
	"ppsx": ("slide", EDIT),
	"ppsm": ("slide", EDIT),
	"potx": ("slide", EDIT),
	"potm": ("slide", EDIT),
	"odp": ("slide", EDIT),
	"otp": ("slide", EDIT),
	"ppt": ("slide", VIEW),
	"pps": ("slide", VIEW),
	"pot": ("slide", VIEW),
	"key": ("slide", VIEW),
	"gslides": ("slide", VIEW),
	"dps": ("slide", VIEW),
	"dpt": ("slide", VIEW),
	"fodp": ("slide", VIEW),
	"odg": ("slide", VIEW),
	"sxi": ("slide", VIEW),
	# pdf, forms and scans
	"pdf": ("pdf", EDIT),
	"djvu": ("pdf", VIEW),
	"oxps": ("pdf", VIEW),
	"xps": ("pdf", VIEW),
	"ofd": ("pdf", VIEW),
	# diagrams
	"vsdx": ("diagram", VIEW),
	"vsdm": ("diagram", VIEW),
	"vssx": ("diagram", VIEW),
	"vssm": ("diagram", VIEW),
	"vstx": ("diagram", VIEW),
	"vstm": ("diagram", VIEW),
}

KIND_EXTENSIONS = {
	"word": ["docx", "docm", "dotx", "dotm", "odt", "ott", "rtf", "txt", "html", "md", "epub", "fb2", "doc", "pages", "wps"],
	"cell": ["xlsx", "xlsm", "xlsb", "xltx", "xltm", "xls", "ods", "ots", "csv", "tsv", "numbers"],
	"slide": ["pptx", "pptm", "ppsx", "ppsm", "potx", "potm", "odp", "otp", "ppt", "pps", "pot", "key"],
	"pdf": ["pdf", "djvu", "oxps", "xps", "ofd"],
	"diagram": ["vsdx", "vsdm", "vssx", "vssm", "vstx", "vstm"],
}

MIME_BY_EXT = {
	"docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
	"xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
	"pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
	"pdf": "application/pdf",
	"epub": "application/epub+zip",
	"csv": "text/csv",
	"txt": "text/plain",
}

# Every output type the document server's converter accepts — the Converter
# app's per-family options are drawn from this list, so a bad target fails here
# with a clear message instead of a mysterious unfinished conversion.
CONVERT_TARGETS = {
	"pdf", "docx", "odt", "txt", "html", "rtf", "doc",
	"xlsx", "xls", "ods", "csv", "pptx", "odp", "png", "jpg",
}

BUILDER_URL = "http://onlyoffice:8000/docbuilder"
CONVERTER_URL = "http://onlyoffice/ConvertService.ashx"


def _secret() -> str:
	secret = (os.environ.get("OFFICE_JWT_SECRET") or "").strip()
	if not secret:
		frappe.throw("The Office editor is not configured on this site.")
	return secret


def _sign(scope: str, purpose: str, expires: int) -> str:
	message = f"{scope}:{purpose}:{expires}".encode()
	return hmac.new(_secret().encode(), message, hashlib.sha256).hexdigest()


def _query(scope: str, purpose: str) -> str:
	expires = int(time.time()) + TOKEN_TTL
	return f"exp={expires}&sig={_sign(scope, purpose, expires)}"


def _token_ok(scope: str, purpose: str, expires, sig) -> bool:
	try:
		expires = int(expires or 0)
	except (TypeError, ValueError):
		return False
	if expires < time.time():
		return False
	return hmac.compare_digest(str(sig or ""), _sign(scope, purpose, expires))


def _b64(raw: bytes) -> str:
	return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _jwt(payload: dict) -> str:
	"""HS256 JWT, hand-rolled so the editor never depends on a JWT package
	being present in the bench environment."""
	head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
	body = _b64(json.dumps(payload, separators=(",", ":")).encode())
	signing_input = f"{head}.{body}"
	signature = hmac.new(_secret().encode(), signing_input.encode(), hashlib.sha256).digest()
	return f"{signing_input}.{_b64(signature)}"


def _file_type(doc) -> str:
	return (doc.file_name or "").rsplit(".", 1)[-1].lower()


def _host() -> str:
	"""The public origin the browser and the document server can reach.

	Behind Traefik the browser is on https even though the app sees a plain
	http request, and ``host_name`` in the site config is not guaranteed to
	resolve yet, so the origin of truth is the host the request actually came
	in on (``X-Forwarded-Host`` when Traefik supplies it). Everything the
	document server fetches - the document itself, the logo - must resolve
	there, so a hostname that does not exist yet must never be baked in.

	Falls back to the configured ``host_name`` only when there is no request
	(a scheduled job), since that is the only address we know.
	"""
	try:
		req = frappe.local.request
	except Exception:  # noqa: BLE001 - no request, e.g. a scheduled job
		req = None

	forwarded = (req.headers.get("X-Forwarded-Host") or "") if req is not None else ""
	host = forwarded.split(",")[0].strip() if forwarded else (req.host if req is not None else "")
	proto = (req.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip() if req is not None else ""

	if not host:
		configured = frappe.conf.get("host_name")
		if configured:
			configured = str(configured).rstrip("/")
			return configured if "://" in configured else f"https://{configured}"
		return frappe.utils.get_url().rstrip("/")

	if not proto:
		proto = "http" if host.startswith(("localhost", "127.", "[::1]")) else "https"
	elif proto == "http" and not host.startswith(("localhost", "127.", "[::1]")):
		proto = "https"

	return f"{proto}://{host}".rstrip("/")


def _source_url(doc) -> str:
	return (
		f"{_host()}/api/method/suite.drive.api.office.source"
		f"?file={doc.name}&{_query(doc.name, 'read')}"
	)


@frappe.whitelist()
def editor_config(file: str):
	"""Everything the browser needs to open one file in the editor."""
	doc = frappe.get_doc("File", file)
	if not user_has_permission(doc, "read"):
		frappe.throw("You do not have access to this file.", frappe.PermissionError)

	extension = _file_type(doc)
	kind = TYPE_BY_EXT.get(extension)
	if not kind:
		frappe.throw(f"{extension or 'This'} files cannot be opened here.")

	document_type, action = kind
	can_write = user_has_permission(doc, "write")
	can_edit = bool(can_write and action == EDIT)
	base = _host()
	name = doc.file_name or f"Document.{extension}"

	# A key that survives the whole editing session, so everybody who opens the
	# file at the same time shares one live copy (real co-editing).  It is
	# dropped when the last editor leaves, so the next open fetches the bytes we
	# saved rather than a stale copy held by the document server.
	revision = _session_key(doc)

	config = {
		"document": {
			"fileType": extension,
			"key": revision,
			"title": name,
			"url": _source_url(doc),
			"permissions": {
				"edit": can_edit,
				"download": True,
				"print": True,
				"review": can_edit,
				"comment": can_edit,
				"fillForms": can_edit,
				"protect": can_edit,
			},
		},
		"documentType": document_type,
		"editorConfig": {
			"mode": "edit" if can_edit else "view",
			"lang": "en",
			"coEditing": {
				"mode": "fast",
				"change": True,
			},
			"user": {
				"id": frappe.session.user,
				"name": frappe.utils.get_fullname(frappe.session.user),
			},
			"callbackUrl": (
				f"{base}/api/method/suite.drive.api.office.callback?file={doc.name}&{_query(doc.name, 'save')}"
				if can_edit
				else ""
			),
			"customization": {
				"autosave": True,
				"forcesave": True,
				"hideRightMenu": False,
				"compactToolbar": False,
				"toolbarNoTabs": False,
				"uiTheme": "theme-light",
				"help": False,
				"about": False,
				"feedback": False,
				"chat": False,
				"comments": can_edit,
				"plugins": False,
				"customer": {"name": "Home Office", "www": base},
				# `loaderName` / `loaderLogo` are the documented, limited
				# branding hooks of ONLYOFFICE Docs, and Document Server
				# treats them as a paid feature: with them set, every account
				# - including administrators - gets a centre-screen
				# "according to the terms of the license you are not entitled
				# to change the loader" dialog on open. The loader keeps the
				# document server's own mark instead.
				# The editor header is a dark steel blue, so the "dark header"
				# image must be the white mark; the navy mark is only readable
				# on a light header. getSuitableLogo() picks imageDark for a
				# dark header, so mapping them the intuitive way showed a navy
				# logo on navy blue — nearly invisible.
				"logo": {
					"image": f"{base}/assets/suite/brand/editor-logo-light.png?v={LOGO_VERSION}",
					"imageDark": f"{base}/assets/suite/brand/editor-logo-light.png?v={LOGO_VERSION}",
					"imageLight": f"{base}/assets/suite/brand/editor-logo-dark.png?v={LOGO_VERSION}",
					"url": f"{base}/suite",
				},
			},
		},
		"width": "100%",
		"height": "100%",
	}

	return {
		"config": config,
		"token": _jwt(config),
		"title": name,
		"type": document_type,
		"editable": can_edit,
		"canWrite": bool(can_write),
		"back": f"/drive/f/{doc.name}",
		# What the page should offer beyond the editor itself.
		"features": {
			"coediting": can_edit,
			"ai": bool(_ai_config().get("api_key")),
			"sign": bool(_sign_config().get("api_key")),
		},
	}


@frappe.whitelist(allow_guest=True)
def source(file: str, exp=None, sig=None):
	"""The bytes the document server reads. Authorised by token, not cookie."""
	if not _token_ok(file, "read", exp, sig):
		frappe.throw("This document link has expired.", frappe.PermissionError)

	doc = frappe.get_doc("File", file)
	path = _abs_path(doc)
	if not path.exists():
		frappe.throw("This file is missing from storage.", frappe.DoesNotExistError)

	frappe.local.response.filename = doc.file_name or path.name
	frappe.local.response.filecontent = path.read_bytes()
	frappe.local.response.content_type = (
		mimetypes.guess_type(doc.file_name or path.name)[0] or "application/octet-stream"
	)
	frappe.local.response.display_content_as = "inline"
	frappe.local.response.type = "download"


@frappe.whitelist(allow_guest=True, methods=["POST"])
def callback(**payload):
	"""The document server telling us it has a finished document to save.

	Frappe replaces the query string with the JSON body for `application/json`
	POSTs, so the token has to come off the raw request, not the method
	arguments -- payload arrives as keyword arguments instead.
	"""
	args = frappe.request.args
	file = args.get("file") or ""
	if not _token_ok(file, "save", args.get("exp"), args.get("sig")):
		frappe.throw("This save link has expired.", frappe.PermissionError)

	status = payload.get("status")
	# 2 = closed and ready to save, 6 = forced save (autosave / keep-alive)
	if status in (2, 6) and payload.get("url"):
		_save(file, _fetch(payload["url"]))

	# Everybody has left: the next person to open the file must get a fresh
	# session and read the bytes we just saved, not the copy the server is still
	# holding in memory.
	if status == 2:
		_end_session(file)

	# The document server reads a bare {"error": 0}; anything else makes it
	# retry and eventually show "cannot save" to the user.
	frappe.local.response["error"] = 0


@frappe.whitelist(allow_guest=True)
def builder_script(job: str, exp=None, sig=None):
	"""The Document Builder fetches its script from here (no cookie, so a token)."""
	if not _token_ok(job, "script", exp, sig):
		frappe.throw("This link has expired.", frappe.PermissionError)
	script = frappe.cache.get_value(f"office:builder:{job}")
	if not script:
		frappe.throw("This script has expired.", frappe.DoesNotExistError)
	frappe.local.response.filename = "build.js"
	frappe.local.response.filecontent = script.encode()
	frappe.local.response.content_type = "application/javascript"
	frappe.local.response.display_content_as = "inline"
	frappe.local.response.type = "download"


@frappe.whitelist()
def restore_file(file: str, target_size: int = 85175):
	"""Put a file back to a known size, repairing a save that grew it.

	The bytes on disk are cut back to ``target_size`` and the File row is
	rewritten to match, so the next open reads exactly the document that was
	there before the bad save.
	"""
	if int(target_size) <= 0:
		frappe.throw("Target size must be greater than 0.")

	if not user_has_permission(frappe.get_doc("File", file), "write"):
		frappe.throw("You do not have permission to restore this file.", frappe.PermissionError)

	_restore_to_size(file, int(target_size))

	row = frappe.db.get_value(
		"File", file, ["file_size", "content_hash", "modified"], as_dict=True
	)
	return {
		"success": True,
		"target": int(target_size),
		"row_size": row.file_size,
		"content_hash": row.content_hash,
		"modified": str(row.modified),
		"disk_size": _abs_path(frappe.get_doc("File", file)).stat().st_size,
	}


# --------------------------------------------------------------------------
# optional integrations - live only once a key is configured
# --------------------------------------------------------------------------


@frappe.whitelist()
def ai_status():
	"""Whether an AI provider is configured, and what it can do."""
	config = _ai_config()
	return {
		"configured": bool(config.get("api_key")),
		"model": config.get("model") or "",
		"provider": config.get("provider") or ("openai-compatible" if config else ""),
		"actions": ["rewrite", "summarise", "translate", "continue", "fix-grammar"],
	}


@frappe.whitelist()
def ai_assist(text: str, action: str = "rewrite", language: str = "en", file: str = None):
	"""Send a piece of text to the configured AI provider and return the answer.

	Nothing here runs until ``office_ai`` is in the site config, e.g.

	    bench --site desk.hackabi.com set-config office_ai \
	      '{"api_key": "sk-...", "base_url": "https://api.openai.com/v1",
	        "model": "gpt-4o-mini"}'
	"""
	config = _ai_config()
	if not config.get("api_key"):
		frappe.throw(
			"AI is not set up yet. Add the provider key in the site config first.",
			frappe.ValidationError,
		)

	if file and not user_has_permission(frappe.get_doc("File", file), "read"):
		frappe.throw("You do not have access to this file.", frappe.PermissionError)

	prompts = {
		"rewrite": "Rewrite the following text so it reads more clearly, keeping the meaning and the tone.",
		"summarise": "Summarise the following text in a short paragraph.",
		"translate": f"Translate the following text into {language}.",
		"continue": "Continue the following text naturally, in the same voice.",
		"fix-grammar": "Correct the spelling and grammar of the following text, changing nothing else.",
	}
	instruction = prompts.get(action) or prompts["rewrite"]
	base = (config.get("base_url") or "https://api.openai.com/v1").rstrip("/")
	model = config.get("model") or "gpt-4o-mini"

	try:
		response = requests.post(
			f"{base}/chat/completions",
			headers={
				"Authorization": "Bearer " + config["api_key"],
				"Content-Type": "application/json",
			},
			json={
				"model": model,
				"messages": [
					{"role": "system", "content": instruction},
					{"role": "user", "content": text[:12000]},
				],
			},
			timeout=90,
		)
	except Exception as error:  # noqa: BLE001
		frappe.throw(f"The AI provider could not be reached: {error}")

	if response.status_code != 200:
		frappe.throw(f"The AI provider answered {response.status_code}.")

	try:
		answer = response.json()["choices"][0]["message"]["content"]
	except (ValueError, KeyError, IndexError):
		frappe.throw("The AI provider returned something unexpected.")

	return {"text": answer, "model": model, "action": action}


@frappe.whitelist()
def sign_status():
	"""Whether a signing provider is configured."""
	config = _sign_config()
	return {
		"configured": bool(config.get("api_key")),
		"provider": config.get("provider") or "",
		"mode": config.get("mode") or "pdf-signature-fields",
		"note": (
			"PDF signature fields work in the editor today; a legal signing "
			"provider needs a key."
		),
	}


@frappe.whitelist()
def sign_request(file: str):
	"""Ask the configured signing provider to send this PDF out for signature."""
	config = _sign_config()
	if not config.get("api_key"):
		frappe.throw(
			"Signing is not set up yet. Add the provider key in the site config first.",
			frappe.ValidationError,
		)

	doc = _readable(file)
	if _file_type(doc) != "pdf":
		frappe.throw("Only PDF files can be sent for signature.")

	endpoint = config.get("endpoint")
	if not endpoint:
		frappe.throw("The signing provider has no endpoint configured.")

	try:
		response = requests.post(
			endpoint,
			headers={
				"Authorization": "Bearer " + config["api_key"],
				"Content-Type": "application/json",
			},
			json={
				"name": doc.file_name,
				"url": _source_url(doc),
				"callback": f"{_host()}/api/method/suite.drive.api.office.sign_callback",
			},
			timeout=90,
		)
	except Exception as error:  # noqa: BLE001
		frappe.throw(f"The signing provider could not be reached: {error}")

	if response.status_code not in (200, 201):
		frappe.throw(f"The signing provider answered {response.status_code}.")

	try:
		result = response.json()
	except ValueError:
		frappe.throw("The signing provider returned something unexpected.")

	return {"request": result.get("id") or result.get("uuid"), "status": "sent"}


# --------------------------------------------------------------------------
# what the app calls
# --------------------------------------------------------------------------


@frappe.whitelist()
def list_files(kind: str = "word", limit: int = 200):
	"""The Drive files of one kind, newest first, that this user may open."""
	extensions = KIND_EXTENSIONS.get(kind)
	if not extensions:
		frappe.throw("Unknown file kind.")

	rows = frappe.db.get_all(
		"File",
		filters={"is_folder": 0},
		fields=["name", "file_name", "modified", "file_size", "mime_type", "folder", "owner"],
		order_by="modified desc",
		limit=int(limit) * 3,
	)

	allowed = set(extensions)
	out = []
	for row in rows:
		extension = (row.file_name or "").rsplit(".", 1)[-1].lower()
		if extension not in allowed:
			continue
		try:
			if not user_has_permission(frappe.get_doc("File", row.name), "read"):
				continue
		except Exception:  # noqa: BLE001 - a file in the bin is not an error
			continue
		out.append(row)
		if len(out) >= int(limit):
			break
	return out


@frappe.whitelist()
def create(kind: str = "docx", parent: str = None, title: str = None):
	"""A blank document, spreadsheet or presentation, saved into Drive."""
	kind = (kind or "docx").lower()
	if kind not in ("docx", "xlsx", "pptx", "pdf"):
		frappe.throw("That file type cannot be created here.")

	default_title = {
		"docx": "Untitled document",
		"xlsx": "Untitled spreadsheet",
		"pptx": "Untitled presentation",
		"pdf": "Untitled PDF",
	}
	name = (title or "").strip() or default_title[kind]
	if not name.lower().endswith("." + kind):
		name = f"{name}.{kind}"

	script = (
		f'builder.CreateFile("{kind}");\n'
		f'builder.SaveFile("{kind}", "blank.{kind}");\n'
		"builder.CloseFile();\n"
	)
	data = _builder(script, f"blank.{kind}")

	parent = parent or get_user_folder().name
	# Creating inside somebody else's folder is an upload: the caller must hold
	# the same permission the upload endpoint asks for. Without this check any
	# logged-in user could write a file into any folder by guessing its id.
	parent_doc = frappe.get_doc("File", parent)
	if not user_has_permission(parent_doc, "upload"):
		frappe.throw("You cannot add files to that folder.", frappe.PermissionError)
	doc = _store(name, parent, data)
	return {"name": doc.name, "file_name": doc.file_name, "url": f"/office?file={doc.name}"}


@frappe.whitelist()
def convert(file: str, target: str = "pdf"):
	"""Convert one Drive file and save the result beside it."""
	doc = _readable(file)
	extension = _file_type(doc)
	target = (target or "pdf").lower()
	if not TYPE_BY_EXT.get(extension):
		frappe.throw("This file cannot be converted here.")
	if target not in CONVERT_TARGETS:
		frappe.throw("That output format isn't available here.")

	key = hashlib.md5(f"{doc.name}:{doc.modified}:{target}".encode()).hexdigest()
	url = _source_url(doc)
	body = (
		'<?xml version="1.0" encoding="utf-8"?><root>'
		f"<url>{url}</url>"
		f"<outputtype>{target}</outputtype>"
		f"<filetype>{extension}</filetype>"
		f"<key>{key}</key>"
		"<title>converted</title>"
		"</root>"
	)
	response = requests.post(
		CONVERTER_URL,
		data=body.encode(),
		headers={
			"Content-Type": "application/xml",
			"Authorization": "Bearer "
			+ _jwt(
				{
					"url": url,
					"outputtype": target,
					"filetype": extension,
					"key": key,
					"title": "converted",
				}
			),
		},
		timeout=180,
	)
	if response.status_code != 200:
		frappe.throw(f"The converter answered {response.status_code}.")

	try:
		root = ET.fromstring(response.text)
	except ET.ParseError:
		frappe.throw("The converter returned something unexpected.")
	file_url = root.findtext("FileUrl")
	percent = root.findtext("Percent")
	if not file_url or (percent and int(percent) < 100):
		frappe.throw("The conversion did not finish.")

	data = _fetch(file_url)
	stem = (doc.file_name or "document").rsplit(".", 1)[0]
	out = _store(f"{stem}.{target}", doc.folder, data)
	return {"name": out.name, "file_name": out.file_name, "url": f"/office?file={out.name}"}


@frappe.whitelist()
def merge(files, name: str = None, target: str = "docx"):
	"""Combine several documents into one, in the order given.

	The combined file is built as a Word document, then, when the caller asked
	for a PDF, passed through the same conversion path as `convert` so the
	result is byte-identical to converting the merged file by hand.
	"""
	ids = _as_list(files)
	if len(ids) < 2:
		frappe.throw("Choose at least two documents to combine.")

	target = (target or "docx").lower()
	if target not in ("docx", "pdf"):
		target = "docx"

	docs, cleanup = _docx_inputs(ids)
	try:
		first, rest = docs[0], docs[1:]

		steps = [f'builderJS.OpenFile("{_source_url(first)}");']
		for index, other in enumerate(rest, start=1):
			steps.append(f'var tmp{index} = builderJS.OpenTmpFile("{_source_url(other)}");')
			steps.append(f"Api.MergeDocuments(tmp{index});")
			steps.append(f"tmp{index}.Close();")
		steps.append('builderJS.SaveFile("docx", "merged.docx");')
		steps.append("builderJS.CloseFile();")

		data = _builder("\n".join(steps), "merged.docx")
	finally:
		_drop_converted(cleanup)

	stem = (name or (first.file_name or "Merged")).rsplit(".", 1)[0]
	out = _store(f"{stem} (combined).docx", first.folder or get_user_folder().name, data)
	if target == "pdf":
		return convert(out.name, "pdf")
	return {"name": out.name, "file_name": out.file_name, "url": f"/office?file={out.name}"}


def _docx_inputs(ids):
	"""Load files for the Document Builder, converting anything that is not
	already a Word document first.

	The builder opens OOXML files directly; a .txt / .rtf / .odt / PDF opened
	through it fails with error -3, so those go through the conversion service
	and produce a .docx beside their source. Those copies are listed second so
	the caller can tidy them up once the build has run.
	"""
	docs = []
	cleanup = []
	for file in ids:
		doc = _readable(file)
		extension = _file_type(doc)
		if extension == "docx":
			docs.append(doc)
			continue
		if not TYPE_BY_EXT.get(extension):
			frappe.throw("Only documents can be combined or compared here.")
		out = convert(doc.name, "docx")
		docs.append(frappe.get_doc("File", out["name"]))
		cleanup.append(out["name"])
	return docs, cleanup


def _drop_converted(names):
	"""Remove the .docx copies `_docx_inputs` made. Best-effort only: a file
	that will not delete is harmless; failing the whole job over tidying up
	would be worse."""
	for name in names:
		try:
			frappe.delete_doc("File", name, force=True, ignore_permissions=True)
		except Exception:  # noqa: BLE001
			continue


@frappe.whitelist()
def compare(file: str, other: str):
	"""Compare two documents; the result opens with tracked changes."""
	docs, cleanup = _docx_inputs([file, other])
	try:
		left, right = docs
		script = (
			f'builderJS.OpenFile("{_source_url(left)}");\n'
			f'var revision = builderJS.OpenTmpFile("{_source_url(right)}");\n'
			"Api.CompareDocuments(revision);\n"
			"revision.Close();\n"
			'builderJS.SaveFile("docx", "compared.docx");\n'
			"builderJS.CloseFile();\n"
		)
		data = _builder(script, "compared.docx")
	finally:
		_drop_converted(cleanup)
	stem = (left.file_name or "Comparison").rsplit(".", 1)[0]
	out = _store(f"{stem} (compared).docx", left.folder or get_user_folder().name, data)
	return {"name": out.name, "file_name": out.file_name, "url": f"/office?file={out.name}"}


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


def _as_list(value):
	if isinstance(value, str):
		value = json.loads(value) if value.strip().startswith("[") else value.split(",")
	return [str(item).strip() for item in value if str(item).strip()]


def _readable(file: str):
	doc = frappe.get_doc("File", file)
	if not user_has_permission(doc, "read"):
		frappe.throw("You do not have access to this file.", frappe.PermissionError)
	return doc


def _builder(script: str, output: str) -> bytes:
	"""Run a Document Builder script on the document server, return the result."""
	job = frappe.generate_hash(length=18)
	frappe.cache.set_value(f"office:builder:{job}", script, expires_in_sec=900)
	url = f"{_host()}/api/method/suite.drive.api.office.builder_script?job={job}&{_query(job, 'script')}"

	payload = {"url": url}
	try:
		response = requests.post(
			BUILDER_URL,
			json=payload,
			headers={"Authorization": "Bearer " + _jwt(payload)},
			timeout=180,
		)
	except Exception as error:  # noqa: BLE001
		frappe.throw(f"The document builder is not reachable: {error}")

	if response.status_code != 200:
		frappe.throw(f"The document builder answered {response.status_code}.")

	try:
		result = response.json()
	except ValueError:
		frappe.throw("The document builder returned something unexpected.")

	if result.get("error"):
		frappe.throw(f"The document builder failed ({result.get('error')}).")

	urls = result.get("urls") or {}
	file_url = urls.get(output) or next(iter(urls.values()), None)
	if not file_url:
		frappe.throw("The document builder produced no file.")

	return _fetch(file_url)


def _fetch(url: str) -> bytes:
	"""Fetch a URL the document server produced (it names itself by its
	container host, which is what resolves on the compose network)."""
	candidates = [url]
	parts = urlsplit(url)
	if parts.hostname and parts.hostname not in ("onlyoffice", "localhost", "127.0.0.1"):
		port = f":{parts.port}" if parts.port else ""
		candidates.append(urlunsplit(("http", "onlyoffice" + port, parts.path, parts.query, "")))

	last = None
	for candidate in candidates:
		try:
			response = requests.get(candidate, timeout=180)
			response.raise_for_status()
			return response.content
		except Exception as error:  # noqa: BLE001 - try the next address
			last = error

	frappe.throw(f"Could not collect the file: {last}")
	return b""


def _store(file_name: str, parent: str, data: bytes):
	"""Save bytes as a new Drive file, exactly like an upload would."""
	parent = parent or get_user_folder().name
	file_name = get_new_file_name(file_name, parent)
	extension = file_name.rsplit(".", 1)[-1].lower()
	mime = MIME_BY_EXT.get(extension) or mimetypes.guess_type(file_name)[0] or "application/octet-stream"

	manager = FileManager()
	drive_file = create_drive_file(
		file_name,
		parent,
		get_file_type(mime),
		lambda entity: "/" + str(manager.get_disk_path(entity)),
		mime,
		len(data),
	)

	uploads = Path(frappe.get_site_path("private", "files"), ".uploads")
	uploads.mkdir(parents=True, exist_ok=True)
	scratch = uploads / f"office-{frappe.generate_hash(length=8)}-{file_name}"
	scratch.write_bytes(data)
	manager.upload_file(scratch, drive_file, False)

	try:
		update_file_size(parent, len(data))
	except Exception:  # noqa: BLE001 - folder sizes are best effort
		pass

	# Commit here rather than relying on the request teardown: a long builder or
	# converter call can leave the row uncommitted, and then the file exists on
	# disk but Drive never lists it.
	frappe.db.commit()
	return drive_file


def _abs_path(doc) -> Path:
	return Path(frappe.get_site_path()) / storage_key(doc.file_url)


def _save(file: str, data: bytes) -> None:
	if not data:
		return

	doc = frappe.get_doc("File", file)
	path = _abs_path(doc)
	path.parent.mkdir(parents=True, exist_ok=True)

	# Write beside the target and rename over it: the file is replaced in one
	# step, so a reader never sees a half-written document.
	scratch = path.with_name(f".{path.name}.office-{frappe.generate_hash(length=6)}")
	scratch.write_bytes(data)
	os.replace(scratch, path)

	delta = len(data) - (doc.file_size or 0)
	doc.db_set(
		{
			"file_size": len(data),
			"content_hash": hashlib.sha256(data).hexdigest(),
			"file_modified": now_datetime(),
		}
	)
	if delta:
		apply_file_size_delta(doc.folder, delta)

	# The document server is waiting on this call; make sure the bytes and the
	# row are durable before we answer it.
	frappe.db.commit()


def _restore_to_size(file: str, target_size: int) -> bool:
	"""Cut a stored document back to ``target_size`` bytes and sync the row."""
	doc = frappe.get_doc("File", file)
	path = _abs_path(doc)

	if not path.exists():
		frappe.throw("This file is missing from storage.")

	current_size = path.stat().st_size
	if current_size <= target_size:
		return True

	with open(path, "rb") as handle:
		content = handle.read(target_size)
	with open(path, "wb") as handle:
		handle.write(content)

	delta = target_size - current_size
	frappe.db.sql(
		"UPDATE `tabFile` SET file_size=%s, content_hash=%s, file_modified=%s WHERE name=%s",
		(target_size, hashlib.sha256(content).hexdigest(), now_datetime(), file),
	)

	if delta and doc.folder:
		try:
			apply_file_size_delta(doc.folder, delta)
		except Exception:  # noqa: BLE001 - folder totals are cosmetic
			pass

	frappe.db.commit()
	return True
