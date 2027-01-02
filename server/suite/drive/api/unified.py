"""File endpoints for the isolated Office editors (OpenDoc, OpenCalc, OpenPresent).

The editors run as separate bundles in the browser and talk to these endpoints
instead of holding Drive tokens. Every call goes through Drive's own permission
helpers, and each saves rewrites the file the editor actually has open, so
there is one storage writer per file.

One saver per format, on purpose: `save_docx`, `save_xlsx` and `save_pptx` each
refuse a file that is not theirs, so a Sheets tab cannot write a DOCX no matter
what it posts. They share `_save_office`.
"""

import hashlib

import frappe
from frappe import _
from frappe.utils import now_datetime

from suite.drive.api.office import _file_text, _save, _store
from suite.drive.api.permissions import get_user_access_for_user, user_has_permission
from suite.drive.api.quick_view import quick_view_payload

# Editors stream the whole document in one request. Keep a hard ceiling so a
# runaway client cannot exhaust disk or memory.
MAX_EDITOR_FILE_SIZE = 100 * 1024 * 1024

ZIP_MAGIC = b"PK\x03\x04"

XLSX_ENDINGS = (".xlsx", ".xlsm")
PPTX_ENDINGS = (".pptx", ".pptm")
# Everything `document_info` will describe. The savers are narrower on purpose:
# a Sheets tab holds workbook bytes and must never be able to write a DOCX.
EDITOR_ENDINGS = (".docx", ".xlsx", ".xlsm", ".pptx", ".pptm")


def _get_file(file: str, permission: str):
	doc = frappe.get_doc("File", file)
	if not user_has_permission(doc, permission):
		frappe.throw(_("You do not have access to this file."), frappe.PermissionError)
	return doc


def _check_docx(doc):
	if not (doc.file_name or "").lower().endswith(".docx"):
		frappe.throw(_("This editor only opens DOCX documents."), frappe.ValidationError)


def _check_extension(doc, extensions: tuple[str, ...], message: str):
	if not (doc.file_name or "").lower().endswith(extensions):
		frappe.throw(message, frappe.ValidationError)


def _request_bytes() -> bytes:
	"""Read the saved document from either multipart or a raw body.

	Multipart is what the browser host sends (and what Frappe parses natively);
	the raw-body branch keeps scripted callers working without a form.
	"""
	upload = frappe.request.files.get("document")
	if upload is not None:
		return upload.stream.read() or b""
	return frappe.request.get_data(cache=False) or b""

@frappe.whitelist(methods=["GET"])
def collab_access(file: str):
	"""Collaboration access for the out-of-process sharing service.

	The Node share service cannot ask Frappe's permission system directly, so it
	calls this with the user's cookie. It never writes anything and never returns
	file bytes — it returns who the caller is and which role a share would grant.
	"""
	doc = _get_file(file, "read")
	_check_extension(
		doc,
		EDITOR_ENDINGS,
		_("This editor cannot collaborate on that file type."),
	)
	access = get_user_access_for_user(doc, frappe.session.user)
	role = "editor" if access.get("write") else "viewer"
	return {
		"user": frappe.session.user,
		"full_name": frappe.get_value("User", frappe.session.user, "full_name") or frappe.session.user,
		"role": role,
		"can_edit": bool(access.get("write")),
		"file_name": doc.file_name,
	}


@frappe.whitelist()
def document_info(file: str):
	"""Metadata the editor needs before it fetches the bytes.

	``content_hash`` is an **opaque revision token**, not an algorithm anyone
	should parse. Frappe writes an md5 here for a file that has never been
	edited; our atomic writer replaces it with a SHA-256 on every save. It is
	only ever compared for equality, so the change of algorithm is harmless —
	but a caller must never assume which one it is holding.
	"""
	doc = _get_file(file, "read")
	_check_extension(
		doc,
		EDITOR_ENDINGS,
		_("This editor cannot open that file type."),
	)
	return {
		"name": doc.name,
		"file_name": doc.file_name,
		"file_size": doc.file_size,
		"content_hash": doc.content_hash,
		"modified": str(doc.modified),
		# The editors need to know before they let somebody type: a view-only
		# visitor gets a read-only surface rather than a Save that fails.
		"can_write": bool(user_has_permission(doc, "write")),
	}


# frappe-ui's `call` issues POSTs (params in the JSON/form body); a GET-only
# whitelist made the mobile QuickView 403 in production. Allow both.
@frappe.whitelist()
def quick_view(file: str, limit: int = 60_000):
	"""Small read-only text preview so a phone can read before fetching 10 MB of WASM.

	Uses the same OOXML text extraction and Drive read permission as the Flow
	`read_document` tool. Truncated to `limit` characters (capped server-side)
	so a huge spreadsheet cannot turn a quick view into a large download.
	"""
	doc = _get_file(file, "read")
	_check_extension(
		doc,
		EDITOR_ENDINGS,
		_("This editor cannot open that file type."),
	)
	info = {
		"name": doc.name,
		"file_name": doc.file_name,
		"can_write": bool(user_has_permission(doc, "write")),
	}
	return quick_view_payload(info, _file_text(doc), limit=limit)


def _save_office(file: str, expected_content_hash: str | None, extensions: tuple[str, ...], message: str):
	"""Replace an Office file in place from the request body.

	``expected_content_hash`` implements optimistic concurrency: if the stored
	revision token moved since the editor opened the file, the save is refused
	so the client reloads instead of overwriting someone else's revision. The
	token is compared for equality only (see ``document_info``).
	"""
	doc = _get_file(file, "write")
	_check_extension(doc, extensions, message)

	if expected_content_hash and doc.content_hash and expected_content_hash != doc.content_hash:
		frappe.throw(
			_("This document changed on the server. Reload it before saving."),
			frappe.ValidationError,
		)

	data = _request_bytes()
	if not data:
		frappe.throw(_("The save request was empty."), frappe.ValidationError)
	if len(data) > MAX_EDITOR_FILE_SIZE:
		frappe.throw(_("This document is too large to save."), frappe.ValidationError)
	if not data.startswith(ZIP_MAGIC):
		frappe.throw(_("The uploaded document is not a valid OOXML package."), frappe.ValidationError)

	_save(file, data)

	updated = frappe.db.get_value(
		"File", file, ["content_hash", "modified", "file_size"], as_dict=True
	)
	return {
		"content_hash": updated.content_hash,
		"modified": str(updated.modified),
		"file_size": updated.file_size,
		"sha256": hashlib.sha256(data).hexdigest(),
		"saved_at": now_datetime().isoformat(),
	}


@frappe.whitelist()
def save_docx(file: str, expected_content_hash: str | None = None):
	"""Replace a DOCX in place from the request body."""
	return _save_office(
		file,
		expected_content_hash,
		(".docx",),
		_("This editor only saves DOCX documents."),
	)


@frappe.whitelist()
def save_xlsx(file: str, expected_content_hash: str | None = None):
	"""Replace an XLSX/XLSM in place from the request body (OpenCalc's Save)."""
	return _save_office(
		file,
		expected_content_hash,
		XLSX_ENDINGS,
		_("This editor only saves XLSX workbooks."),
	)


@frappe.whitelist()
def save_pdf(file: str):
	"""Write the request's PDF bytes as a **new** file beside its source.

	The PDF a writer exports is a sibling, never an overwrite: Drive keeps the
	DOCX and the PDF side by side, exactly like "Save As" in any editor. The
	caller needs write access to the source, and the result is minimal metadata
	for the toast and the link.
	"""
	doc = _get_file(file, "write")
	_check_extension(
		doc,
		(".docx",),
		_("This editor PDF-exports DOCX documents."),
	)
	data = _request_bytes()
	if not data:
		frappe.throw(_("The export produced no bytes."), frappe.ValidationError)
	if len(data) > MAX_EDITOR_FILE_SIZE:
		frappe.throw(_("This export is too large to save."), frappe.ValidationError)
	if not data.startswith(b"%PDF-"):
		frappe.throw(_("The export did not produce a PDF."), frappe.ValidationError)
	created = _store(f"{doc.file_name.rsplit('.', 1)[0]}.pdf", doc.folder, data)
	return {
		"name": created.name,
		"file_name": created.file_name,
		"file_size": len(data),
	}


@frappe.whitelist()
def save_pptx(file: str, expected_content_hash: str | None = None):
	"""Replace a PPTX/PPTM in place from the request body (OpenPresent's Save)."""
	return _save_office(
		file,
		expected_content_hash,
		PPTX_ENDINGS,
		_("This editor only saves PPTX presentations."),
	)

