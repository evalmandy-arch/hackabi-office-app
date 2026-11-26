"""Suite PDF — the single Drive-backed PDF engine served by self-hosted PrivaTools.

The browser never talks to the tool service. Every call is a same-origin Suite
API request; this module checks Drive permissions, streams the bytes to the
internal service, and writes the result back into Drive as a new file.

Service configuration (site config, never exposed to the browser):
    privatools_api_url   default http://127.0.0.1:8000
    privatools_api_key   API key sent as X-API-Key
    privatools_trusted_tools  enable redaction / signature verification
    privatools_max_mb    upload ceiling per request (default 50)
"""

from __future__ import annotations

import json
import mimetypes
from pathlib import Path

import frappe
import requests
from werkzeug.datastructures import FileStorage

from suite.drive.api.permissions import user_has_permission
from suite.drive.utils import (
    create_drive_file,
    get_file_type,
    get_new_file_name,
    get_user_folder,
    update_file_size,
)
from suite.drive.utils.files import FileManager

DEFAULT_API_URL = "http://127.0.0.1:8000"
MAX_UPLOAD_MB = 50
REQUEST_TIMEOUT = 300


def field(name, label, type="text", default=None, options=None):
    return {
        "name": name,
        "label": label,
        "type": type,
        "default": default,
        "options": options or [],
    }


# slug -> upstream route(s), label, family, input count, option fields.
# `chain` runs the output of one upstream route into the next (HEIC/SVG -> PDF).
TOOL_CATALOG = {
    # ---- Organize / edit -------------------------------------------------
    "merge": ("merge", "Merge PDFs", "organize", "many", [], None),
    "split": ("split", "Split PDF", "organize", "one", [field("mode", "Split by", "select", "range", ["range", "size", "bookmarks", "text", "half"]), field("value", "Value", "text", "")], None),
    "extract-pages": ("extract-pages", "Extract pages", "organize", "one", [field("pages", "Pages (e.g. 1-3,5)", "text", "")], None),
    "extract-images": ("extract-images", "Extract images", "organize", "one", [], None),
    "delete-pages": ("delete-pages", "Delete pages", "organize", "one", [field("pages", "Pages to delete", "text", "")], None),
    "organize-pages": ("organize-pages", "Reorder pages", "organize", "one", [field("order", "New order (e.g. 3,1,2)", "text", "")], None),
    "rotate": ("rotate", "Rotate pages", "organize", "one", [field("degrees", "Degrees", "select", "90", ["90", "180", "270"])], None),
    "reverse": ("reverse-pdf", "Reverse pages", "organize", "one", [], None),
    "remove-blank-pages": ("remove-blank-pages", "Remove blank pages", "organize", "one", [], None),
    "crop": ("crop", "Crop pages", "organize", "one", [field("margin", "Margin (pt)", "number", 20)], None),
    "n-up": ("nup", "N-up pages", "organize", "one", [field("pages_per_sheet", "Pages per sheet", "select", "2", ["2", "4", "6", "8", "9", "16"])], None),
    "booklet": ("booklet", "Booklet", "organize", "one", [], None),
    "bates-numbering": ("bates-numbering", "Bates numbering", "organize", "one", [field("prefix", "Prefix", "text", "")], None),
    # ---- Optimize / repair ------------------------------------------------
    "compress": ("compress", "Compress PDF", "optimize", "many", [field("level", "Level", "select", "recommended", ["light", "recommended", "extreme", "email", "print", "archive", "web"]), field("target_size_mb", "Target size (MB)", "number", None)], None),
    "resize": ("resize", "Resize page size", "optimize", "one", [field("size", "Page size", "select", "a4", ["a4", "letter", "legal", "a3", "a5"])], None),
    "grayscale": ("grayscale", "Grayscale", "optimize", "one", [], None),
    "flatten": ("flatten", "Flatten", "optimize", "one", [], None),
    "deskew": ("deskew", "Deskew scans", "optimize", "one", [], None),
    "repair": ("repair", "Repair PDF", "optimize", "one", [], None),
    "invert": ("invert-colors", "Invert colours", "optimize", "one", [], None),
    "web-optimize": ("web-optimize", "Web optimize", "optimize", "one", [], None),
    "pdfa-validator": ("pdfa-validator", "PDF/A validator", "optimize", "one", [], None),
    # ---- Privacy / security ----------------------------------------------
    "strip-metadata": ("strip-metadata", "Strip metadata", "security", "one", [], None),
    "sanitize": ("sanitize", "Sanitize PDF", "security", "one", [], None),
    "protect": ("protect", "Protect with password", "security", "one", [field("password", "New password", "password", ""), field("permissions", "Allow printing", "select", "yes", ["yes", "no"])], None),
    "unlock": ("unlock", "Unlock PDF", "security", "one", [field("password", "Password", "password", "")], None),
    "permissions": ("set-permissions", "Set permissions", "security", "one", [field("password", "Owner password", "password", ""), field("allow_print", "Allow print", "select", "yes", ["yes", "no"]), field("allow_copy", "Allow copy", "select", "yes", ["yes", "no"])], None),
    "redact": ("redact", "Redact content", "security", "one", [field("terms", "Text to redact (one per line)", "textarea", "")], None),
    "verify-signature": ("verify-signature", "Verify signature", "security", "one", [], None),
    # ---- Branding / markup ------------------------------------------------
    "watermark": ("watermark", "Watermark", "markup", "one", [field("text", "Watermark text", "text", "")], None),
    "page-numbers": ("page-numbers", "Page numbers", "markup", "one", [field("position", "Position", "select", "bottom-right", ["bottom-right", "bottom-center", "top-right", "top-center"])], None),
    "header-footer": ("header-footer", "Header / footer", "markup", "one", [field("header", "Header", "text", ""), field("footer", "Footer", "text", "")], None),
    "stamp": ("stamp-pdf", "Stamp", "markup", "one", [field("text", "Stamp text", "text", "")], None),
    "annotate": ("annotate-pdf", "Annotate", "markup", "one", [], None),
    "highlight": ("highlight", "Highlight text", "markup", "one", [field("terms", "Text to highlight", "text", "")], None),
    "edit": ("edit-pdf", "Edit PDF", "markup", "one", [], None),
    "attachment": ("add-attachment", "Add attachment", "markup", "one", [field("name", "Attachment name", "text", "")], None),
    "bookmarks": ("bookmarks", "Bookmarks", "markup", "one", [], None),
    "hyperlinks": ("add-hyperlinks", "Add hyperlinks", "markup", "one", [field("urls", "URLs (one per line)", "textarea", "")], None),
    "shapes": ("add-shapes", "Add shapes", "markup", "one", [], None),
    "whiteout": ("whiteout-pdf", "White out", "markup", "one", [], None),
    "overlay": ("overlay", "Overlay", "markup", "many", [], None),
    "alternate-mix": ("alternate-mix", "Alternate mix", "markup", "many", [], None),
    "bates-remove": ("bates-remove", "Remove Bates numbering", "markup", "one", [], None),
    "delete-annotations": ("delete-annotations", "Delete annotations", "markup", "one", [], None),
    "hidden-text": ("hidden-text-checker", "Check hidden text", "markup", "one", [], None),
    "form-fill": ("fill-form", "Fill form", "markup", "one", [], None),
    "form-creator": ("form-creator", "Create form", "markup", "one", [], None),
    "accessibility-check": ("accessibility-check", "Accessibility check", "markup", "one", [], None),
    # ---- Convert ---------------------------------------------------------
    "office-to-pdf": ("office-to-pdf", "Office to PDF", "convert", "one", [], None),
    "image-to-pdf": ("image-to-pdf", "Images to PDF", "convert", "many", [], None),
    "html-to-pdf": ("html-to-pdf", "HTML to PDF", "convert", "one", [], None),
    "markdown-to-pdf": ("markdown-to-pdf", "Markdown to PDF", "convert", "one", [], None),
    "csv-to-pdf": ("csv-to-pdf", "CSV to PDF", "convert", "one", [], None),
    "json-to-pdf": ("json-to-pdf", "JSON to PDF", "convert", "one", [], None),
    "xml-to-pdf": ("xml-to-pdf", "XML to PDF", "convert", "one", [], None),
    "rtf-to-pdf": ("rtf-to-pdf", "RTF to PDF", "convert", "one", [], None),
    "epub-to-pdf": ("epub-to-pdf", "EPUB to PDF", "convert", "one", [], None),
    "txt-to-pdf": ("txt-to-pdf", "Text to PDF", "convert", "one", [], None),
    "url-to-pdf": ("url-to-pdf", "URL to PDF", "convert", "none", [field("url", "URL", "text", "")], None),
    "heic-to-pdf": (None, "HEIC to PDF", "convert", "one", [], ["heic-to-jpg", "image-to-pdf"]),
    "svg-to-pdf": (None, "SVG to PDF", "convert", "one", [], ["svg-to-png", "image-to-pdf"]),
    "pdf-to-text": ("pdf-to-text", "PDF to text", "convert", "one", [], None),
    "pdf-to-image": ("pdf-to-image", "PDF to images", "convert", "one", [field("format", "Image format", "select", "png", ["png", "jpg", "webp"])], None),
    "pdf-to-html": ("pdf-to-html", "PDF to HTML", "convert", "one", [], None),
    "pdf-to-svg": ("pdf-to-svg", "PDF to SVG", "convert", "one", [], None),
    "pdf-to-markdown": ("pdf-to-markdown", "PDF to Markdown", "convert", "one", [], None),
    "pdf-to-long-image": ("pdf-to-long-image", "PDF to long image", "convert", "one", [], None),
    "pdf-to-tables": ("extract-tables", "Extract tables", "convert", "one", [], None),
    "pdf-to-word": ("pdf-to-word", "PDF to Word", "convert", "one", [], None),
    "pdf-to-excel": ("pdf-to-excel", "PDF to Excel", "convert", "one", [], None),
    "pdf-to-pptx": ("pdf-to-pptx", "PDF to PowerPoint", "convert", "one", [], None),
    "pdf-to-rtf": ("pdf-to-rtf", "PDF to RTF", "convert", "one", [], None),
    "pdf-to-epub": ("pdf-to-epub", "PDF to EPUB", "convert", "one", [], None),
    "pdf-to-pdfa": ("pdf-to-pdfa", "PDF to PDF/A", "convert", "one", [], None),
    "compare": ("compare", "Compare documents", "convert", "many", [], None),
    "ocr": ("ocr", "OCR PDF", "convert", "one", [field("language", "Language", "select", "eng", ["eng", "fra", "deu", "spa", "ita", "por", "nld", "rus", "pol", "tur", "jpn", "kor", "chi_sim", "chi_tra", "ara", "hin", "vie"])], None),
}

# Tools that must stay off until their verification gates pass.
TRUSTED_TOOLS = {"redact", "verify-signature"}

FAMILIES = [
    {"id": "organize", "label": "Organize"},
    {"id": "optimize", "label": "Optimize & repair"},
    {"id": "security", "label": "Privacy & security"},
    {"id": "markup", "label": "Edit & markup"},
    {"id": "convert", "label": "Convert"},
]


def _config(key, default=None):
    return frappe.conf.get(key, default)


def _trusted_enabled():
    return bool(_config("privatools_trusted_tools", False))


def _api_base():
    return (_config("privatools_api_url", DEFAULT_API_URL) or DEFAULT_API_URL).rstrip("/")


def _api_key():
    return _config("privatools_api_key") or ""


def _tool_entry(slug):
    item = TOOL_CATALOG.get(slug)
    if not item:
        frappe.throw("Unknown tool.", frappe.ValidationError)
    if slug in TRUSTED_TOOLS and not _trusted_enabled():
        frappe.throw("This tool is not enabled on this site.", frappe.PermissionError)
    return item


@frappe.whitelist()
def get_catalog():
    """Families and tools this user may run; no service secrets are returned."""
    out = []
    for slug, item in TOOL_CATALOG.items():
        if slug in TRUSTED_TOOLS and not _trusted_enabled():
            continue
        route, label, family, inputs, fields, chain = item
        out.append({
            "id": slug,
            "label": label,
            "family": family,
            "inputs": inputs,
            "fields": fields,
            "chained": bool(chain),
        })
    return {"families": FAMILIES, "tools": out, "max_mb": int(_config("privatools_max_mb", MAX_UPLOAD_MB))}


def _readable(name):
    doc = frappe.get_doc("File", name)
    if not user_has_permission(doc, "read"):
        frappe.throw("You do not have access to this file.", frappe.PermissionError)
    return doc


def _bytes_for(name):
    doc = _readable(name)
    content = doc.get_content()
    if isinstance(content, str):
        content = content.encode()
    limit = int(_config("privatools_max_mb", MAX_UPLOAD_MB)) * 1024 * 1024
    if len(content) > limit:
        frappe.throw("That file is too large for Tools.", frappe.ValidationError)
    return doc.file_name or name, content, doc.mime_type or "application/octet-stream"


def _post(route, files, options):
    headers = {"Accept": "*/*"}
    key = _api_key()
    if key:
        headers["X-API-Key"] = key
    try:
        response = requests.post(
            f"{_api_base()}/api/{route}",
            files=files,
            data={k: v for k, v in (options or {}).items() if v not in (None, "")},
            headers=headers,
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException as error:
        frappe.throw(f"The Tools service could not be reached: {error}", frappe.ValidationError)
    if response.status_code != 200:
        detail = response.text[:400]
        try:
            detail = response.json().get("detail") or detail
        except ValueError:
            pass
        frappe.throw(f"The tool failed ({response.status_code}): {detail}", frappe.ValidationError)
    content_type = response.headers.get("Content-Type", "application/octet-stream")
    if content_type.startswith("application/json"):
        frappe.throw("The tool returned no file. Check the options and try again.", frappe.ValidationError)
    disposition = response.headers.get("Content-Disposition", "")
    name = ""
    if "filename=" in disposition:
        name = disposition.split("filename=", 1)[1].strip().strip('"')
    return name, response.content, content_type


def _store(file_name, data, parent=None):
    """Save bytes into Drive beside the source, using the existing Drive store."""
    parent = parent or get_user_folder().name
    file_name = get_new_file_name(file_name, parent)
    mime = mimetypes.guess_type(file_name)[0] or "application/octet-stream"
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
    scratch = uploads / f"pdf-{frappe.generate_hash(length=8)}-{file_name}"
    scratch.write_bytes(data)
    manager.upload_file(scratch, drive_file, False)
    try:
        update_file_size(parent, len(data))
    except Exception:  # noqa: BLE001 - folder size is best effort
        pass
    frappe.db.commit()
    return drive_file


@frappe.whitelist()
def run(tool: str, files: str = None, options: str = None, parent: str = None):
    """Run one tool over Drive files and save the result back into Drive."""
    if frappe.session.user == "Guest":
        frappe.throw("Sign in to use Tools.", frappe.PermissionError)
    item = _tool_entry(tool)
    route, label, family, inputs, fields, chain = item
    names = json.loads(files) if isinstance(files, str) else (files or [])
    if isinstance(names, str):
        names = [names]
    names = [str(n) for n in names if n]
    opts = json.loads(options) if isinstance(options, str) else (options or {})
    if not isinstance(opts, dict):
        frappe.throw("Invalid options.", frappe.ValidationError)

    if inputs == "one" and len(names) != 1:
        frappe.throw("Choose exactly one file.")
    if inputs == "many" and len(names) < 2:
        frappe.throw("Choose at least two files.")
    if inputs == "none":
        names = []

    payload = [(n, data, mime) for n, data, mime in (_bytes_for(x) for x in names)]
    if parent:
        parent_doc = frappe.get_doc("File", parent)
        if not user_has_permission(parent_doc, "upload"):
            frappe.throw("You cannot add files to that folder.", frappe.PermissionError)

    routes = chain or [route]
    result_name, result_bytes, result_type = "", b"", ""
    for index, step in enumerate(routes):
        if index == 0:
            step_files = [
                ("files", (n, data, mime)) for n, data, mime in payload
            ]
            step_options = opts
        else:
            stem = (result_name or f"{tool}-output").rsplit(".", 1)[0]
            ext = "jpg" if step == "image-to-pdf" else "png"
            step_files = [("files", (f"{stem}.{ext}", result_bytes, result_type))]
            step_options = {}
        result_name, result_bytes, result_type = _post(step, step_files, step_options)

    if not result_name:
        stem = names[0].rsplit(".", 1)[0] if names else tool
        ext = result_type.split("/")[-1].replace("jpeg", "jpg") or "pdf"
        result_name = f"{stem}-{tool}.{ext}"

    saved = _store(result_name, result_bytes, parent)
    frappe.logger("pdf").info(
        "tool=%s user=%s inputs=%s result=%s", tool, frappe.session.user, names, saved.name
    )
    return {
        "name": saved.name,
        "file_name": saved.file_name,
        "url": (
            "/api/method/suite.drive.api.files.get_file_content"
            f"?entity_name={saved.name}&trigger_download=0"
        ),
    }
