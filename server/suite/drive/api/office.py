"""Office editing inside the Suite: one login, one file, no copies.

A file opened from Drive is edited by the Suite's own engines: OpenDoc for
Word documents (`/writer/docx/<id>`), OpenCalc for spreadsheets
(`/sheets/xlsx/<id>`) and OpenPresent for presentations
(`/slides/pptx/<id>`). Saving is a write over the bytes the reader opened, through
`suite.drive.api.unified` with the file's SHA-256 as the optimistic
concurrency check, so a stale tab can never overwrite somebody else's save.

The same module also drives the tools the editors cannot do alone:

* ``create``     - a blank document, spreadsheet, presentation or PDF, made
                   from the checked-in templates in ``drive/templates`` so a
                   new file never depends on an external service
* ``open_url``   - the engine that owns a file, for ``/office?file=<id>`` and
                   anything else holding an old link
* ``list_files`` - the Drive files of one kind, for the Writer/Slides/Sheets pages
* ``ai_status`` / ``ai_assist`` - AI actions, live once a provider key is set
* ``sign_status`` / ``sign_request`` - e-signature, live once a key is set
"""

import hashlib
import json
import mimetypes
import os
from pathlib import Path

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

# Empty files shipped with the app. `create` copies one of these instead of
# asking the Document Builder for a blank: a new file then works even when the
# document server is down, and it never depends on the server's bearer header
# being accepted by the app in front of it.
BLANK_DIR = Path(__file__).resolve().parent.parent / "templates"


def _file_type(doc) -> str:
	return (doc.file_name or "").rsplit(".", 1)[-1].lower()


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
	"""Whether a signing provider is configured.

	Sending a PDF to an external e-signature provider needs a URL that provider
	can fetch, and it has no session on this site. The external file source that
	existed for that purpose was removed together with the document server, so
	signing reports itself unavailable until a provider integration ships with
	one that sends the bytes inline.
	"""
	config = _sign_config()
	return {
		"configured": False,
		"provider": config.get("provider") or "",
		"mode": config.get("mode") or "pdf-signature-fields",
		"note": (
			"PDF signature fields work in the editor today; sending a file to an "
			"external e-signature provider is not available in this build."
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
	frappe.throw(
		"Sending a file to an external e-signature provider is not available "
		"in this build: the external file source that provider would need is "
		"not implemented.",
		frappe.ValidationError,
	)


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

	data = _blank(kind)

	parent = parent or get_user_folder().name
	# Creating inside somebody else's folder is an upload: the caller must hold
	# the same permission the upload endpoint asks for. Without this check any
	# logged-in user could write a file into any folder by guessing its id.
	parent_doc = frappe.get_doc("File", parent)
	if not user_has_permission(parent_doc, "upload"):
		frappe.throw("You cannot add files to that folder.", frappe.PermissionError)
	doc = _store(name, parent, data)
	return {"name": doc.name, "file_name": doc.file_name, "url": _open_url(doc)}


@frappe.whitelist()
def open_url(file: str):
	"""Where an existing file should be opened.

	`/office?file=<id>` predates the owned engines and is still the URL in old
	links, bookmarks and deep links. The page asks this instead of guessing
	from the extension, so the mapping lives in one place: the same `_open_url`
	that `create` returns.
	"""
	return _open_url(_readable(file))



def _readable(file: str):
	doc = frappe.get_doc("File", file)
	if not user_has_permission(doc, "read"):
		frappe.throw("You do not have access to this file.", frappe.PermissionError)
	return doc


def _blank(kind: str) -> bytes:
	"""Bytes for a new, empty file of ``kind``, without the document server.

	A blank file has no content to generate, so the package is a checked-in
	template rather than a Document Builder round trip. That is also what keeps
	"New" working when the document server is down, or when the app in front of
	it rejects the bearer header the server attaches to every download.
	"""
	path = BLANK_DIR / f"blank.{kind}"
	try:
		return path.read_bytes()
	except OSError as error:
		frappe.throw(f"The blank {kind} template is missing ({error.strerror}).")


def _open_url(doc) -> str:
	"""Where the browser should land after a file is created.

	Each format opens in the engine that owns it: Word in OpenDoc,
	spreadsheets in OpenCalc, presentations in OpenPresent. A format with no
	engine has no editor in the Suite, so the file itself is the destination
	and the browser decides what to do with it.
	"""
	extension = _file_type(doc)
	if extension in ("docx", "docm"):
		return f"/writer/docx/{doc.name}"
	if extension == "xlsx":
		return f"/sheets/xlsx/{doc.name}"
	if extension == "pptx":
		return f"/slides/pptx/{doc.name}"
	return (
		"/api/method/suite.drive.api.files.get_file_content"
		f"?entity_name={doc.name}&trigger_download=0"
	)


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

	# Commit here rather than relying on the request teardown: a long storage
	# write can leave the row uncommitted, and then the file exists on disk but
	# Drive never lists it.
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


