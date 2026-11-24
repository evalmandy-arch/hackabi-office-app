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
import re
import zipfile
from pathlib import Path
from lxml import etree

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


def _ai_completion(system: str, user: str, config: dict) -> str:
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
					{"role": "system", "content": system},
					{"role": "user", "content": user[:12000]},
				],
			},
			timeout=90,
		)
	except Exception as error:  # noqa: BLE001
		frappe.throw(f"The AI provider could not be reached: {error}")

	if response.status_code != 200:
		frappe.throw(f"The AI provider answered {response.status_code}.")

	try:
		return response.json()["choices"][0]["message"]["content"]
	except (ValueError, KeyError, IndexError):
		frappe.throw("The AI provider returned something unexpected.")


@frappe.whitelist()
def ai_assist(text: str, action: str = "rewrite", language: str = "en", file: str = None):
	"""Send a piece of text to the configured AI provider and return the answer.

	Nothing here runs until ``office_ai`` is in the site config, e.g.

	    bench --site office.hackabi.com set-config office_ai \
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
	answer = _ai_completion(instruction, text, config)
	return {"text": answer, "model": config.get("model") or "gpt-4o-mini", "action": action}


def _xml_text(data: bytes) -> str:
	"""Plain text of an OOXML part, with tags removed."""
	try:
		root = etree.fromstring(data)
	except Exception as error:  # noqa: BLE001 - a malformed part is skipped, not fatal
		frappe.log_error(f"office: could not parse OOXML text: {error}", "office.ai_file")
		return ""
	parts = [el.text for el in root.iter() if el.text]
	return " ".join(part.strip() for part in parts if part and part.strip())


def _docx_text(path: Path) -> str:
	try:
		with zipfile.ZipFile(path) as archive:
			return _xml_text(archive.read("word/document.xml"))
	except Exception as error:  # noqa: BLE001
		frappe.log_error(f"office: could not read docx text: {error}", "office.ai_file")
		return ""


def _xn(tag: str) -> str:
	"""Local name of a tag, whatever namespace prefix it carries."""
	return tag.split("}", 1)[-1]


def _xlsx_text(path: Path) -> str:
	"""Cell values of a workbook, with shared strings resolved.

	Parsed by hand rather than through openpyxl so a malformed `docProps`
	(the one thing a generator may write badly without affecting the sheet
	data) cannot make AI actions fail on an otherwise readable file.
	"""
	try:
		with zipfile.ZipFile(path) as archive:
			names = archive.namelist()
			strings = []
			if "xl/sharedStrings.xml" in names:
				root = etree.fromstring(archive.read("xl/sharedStrings.xml"))
				strings = [el.text for el in root.iter() if _xn(el.tag) == "t" and el.text]

			sheets = sorted(
				(name for name in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name)),
				key=lambda name: int(re.search(r"\d+", name.rsplit("/", 1)[-1]).group()),
			)

			lines = []
			for index, name in enumerate(sheets, 1):
				root = etree.fromstring(archive.read(name))
				lines.append(f"# sheet {index}")
				for row in root.iter():
					if _xn(row.tag) != "row":
						continue
					cells = []
					for cell in row:
						if _xn(cell.tag) != "c":
							continue
						text_node = next((el for el in cell.iter() if _xn(el.tag) == "t"), None)
						value_node = next((el for el in cell.iter() if _xn(el.tag) == "v"), None)
						if (value_node is not None and value_node.text) and cell.get("t") == "s":
							idx = int(value_node.text)
							value = strings[idx].strip() if idx < len(strings) else ""
						elif text_node is not None and text_node.text:
							value = text_node.text.strip()
						elif value_node is not None and value_node.text:
							value = value_node.text.strip()
						else:
							value = ""
						if value:
							cells.append(value)
					if cells:
						lines.append(" | ".join(cells))
					if len(lines) >= 2000:
						lines.append("… (truncated)")
						return "\n".join(lines)
			return "\n".join(lines)
	except Exception as error:  # noqa: BLE001
		frappe.log_error(f"office: could not read xlsx text: {error}", "office.ai_file")
		return ""


def _pptx_text(path: Path) -> str:
	try:
		with zipfile.ZipFile(path) as archive:
			slide_names = sorted(
				(name for name in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)),
				key=lambda name: int(re.search(r"\d+", name.rsplit("/", 1)[-1]).group()),
			)
			return "\n".join(
				_xml_text(archive.read(name)) for name in slide_names if _xml_text(archive.read(name))
			)
	except Exception as error:  # noqa: BLE001
		frappe.log_error(f"office: could not read pptx text: {error}", "office.ai_file")
		return ""


def _file_text(doc) -> str:
	extension = _file_type(doc).lower()
	if extension in ("docx", "docm", "dotx", "dotm"):
		return _docx_text(_abs_path(doc))
	if extension in ("xlsx", "xlsm"):
		return _xlsx_text(_abs_path(doc))
	if extension in ("pptx", "pptm"):
		return _pptx_text(_abs_path(doc))
	return ""


_AI_SYSTEM = {
	"summarise": "You are summarising an Office document for the person who opened it. Be brief and factual.",
	"key-points": "List the key points of this Office document as a short bullet list.",
	"ask": "Answer the question about this Office document. If the answer is not in the document, say so plainly.",
	"todos": "Extract a checklist of action items and open questions from this Office document.",
	"review": "Review this Office document: what is wrong, unclear or missing? Be concrete and short.",
	"translate": "Translate this Office document into {language}. Keep names, numbers and layout cues intact.",
}


@frappe.whitelist()
def ai_file(file: str, action: str = "summarise", question: str = "", language: str = "en"):
	"""Ask the configured AI provider about a Drive file.

	The file's text is extracted server-side (DOCX paragraph text, XLSX cell
	values, PPTX slide text) and only that text goes to the provider — never
	the file bytes and never anything outside the readable part of the
	document. The caller needs read permission on the file.
	"""
	config = _ai_config()
	if not config.get("api_key"):
		frappe.throw(
			"AI is not set up yet. Add the provider key in the site config first.",
			frappe.ValidationError,
		)
	doc = _readable(file)
	text = _file_text(doc)
	if not text.strip():
		frappe.throw(
			"This file has no readable text for the AI to use.",
			frappe.ValidationError,
		)
	system = (_AI_SYSTEM.get(action) or _AI_SYSTEM["summarise"]).replace("{language}", language)
	if action == "ask":
		system = f"{system}\n\nQuestion: {(question or '').strip() or 'What is this document about?'}"
	prompt = f"<{doc.file_name}>\n{text[:12000]}"
	answer = _ai_completion(system, prompt, config)
	return {
		"text": answer,
		"model": config.get("model") or "gpt-4o-mini",
		"action": action,
		"file_name": doc.file_name,
	}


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
	# Production signing is the pinned SignuDoc service at /sign. The old
	# external-file-source path is still unavailable, but the app itself is a
	# first-class suite app and reports itself configured once its site keys
	# are set (see suite.suite_core.desk_admin.app_services).
	signudoc_ready = bool(frappe.conf.get("suite_sign_url") or frappe.conf.get("suite_sign_resend_key"))
	return {
		"configured": signudoc_ready,
		"provider": config.get("provider") or ("signudoc" if signudoc_ready else ""),
		"mode": config.get("mode") or "pdf-signature-fields",
		"path": "/sign" if signudoc_ready else "",
		"note": (
			"SignuDoc is installed at /sign. Open it to send, sign and seal envelopes."
			if signudoc_ready
			else "SignuDoc is not configured on this site yet."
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
		"Use the Sign app at /sign to send this PDF for signature. The older "
		"inline Drive sign_request path is not implemented.",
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


