"""Suite PDF — Drive-backed PDF work run through self-hosted pdfcraft.

The browser only calls this module. Drive permissions are checked here, bytes
are handed to the pinned pdfcraft CLI inside a confined root, and the result is
saved back into Drive as a new file. No file store or serializer is introduced.
"""

from __future__ import annotations

import io
import json
import mimetypes
import subprocess
import tempfile
import zipfile
from pathlib import Path

import frappe

from suite.drive.api.permissions import user_has_permission
from suite.drive.utils import (
    create_drive_file,
    get_file_type,
    get_new_file_name,
    get_user_folder,
    update_file_size,
)
from suite.drive.utils.files import FileManager

DEFAULT_CLI = "/home/frappe/frappe-bench/sites/.tools/pdfcraft-cli"
TRUSTED_TOOLS = {"redact"}
MAX_UPLOAD_MB = 50
TIMEOUT = 300

# id -> (pdfcraft tool, fields, input count, needs doc, built from several inputs)
TOOLS = {
    "merge": ("doc_combine", [], "many", False, True),
    "split": ("doc_split", ["every", "before"], "one", True, False),
    "extract-pages": ("page_extract", ["pages", "separate"], "one", True, False),
    "delete-pages": ("page_delete", ["pages"], "one", True, False),
    "reorder-pages": ("page_move", ["pages", "before"], "one", True, False),
    "rotate": ("page_rotate", ["degrees", "subset"], "one", True, False),
    "reverse": ("page_reverse", [], "one", True, False),
    "insert-blank": ("page_insert_blank", ["pages", "before"], "one", True, False),
    "metadata": ("doc_hidden_info", [], "one", True, False),
    "strip-hidden": ("doc_remove_hidden", ["categories"], "one", True, False),
    "audit-redactions": ("doc_audit_redactions", [], "one", True, False),
    "protect": ("doc_protect", ["open_password", "permissions_password", "permissions"], "one", True, False),
    "unlock": ("doc_unprotect", ["password"], "one", True, False),
    "redact": ("redact_apply", ["find", "words", "whole_pages", "overlay"], "one", True, False),
    "watermark": ("doc_watermark", ["text", "behind", "opacity"], "one", True, False),
    "header-footer": ("doc_header_footer", ["header_left", "header_center", "header_right", "footer_left", "footer_center", "footer_right"], "one", True, False),
    "bookmarks": ("bookmark_list", [], "one", True, False),
    "bookmark-add": ("bookmark_add", ["title", "page", "parent"], "one", True, False),
    "comment": ("comment_add", ["type", "find", "contents"], "one", True, False),
    "attachment-add": ("attachment_add", ["path", "name"], "one", True, False),
    "hyperlink": ("link_add", ["url", "rect"], "one", True, False),
    "set-info": ("doc_set_info", ["title", "author", "subject", "keywords"], "one", True, False),
    "export-images": ("doc_export_images", ["folder", "format"], "one", True, False),
    "accessibility-check": ("accessibility_check", [], "one", True, False),
}

LABELS = {
    "merge": "Combine PDFs", "split": "Split PDF", "extract-pages": "Extract pages",
    "delete-pages": "Delete pages", "reorder-pages": "Reorder pages", "rotate": "Rotate pages",
    "reverse": "Reverse pages", "insert-blank": "Insert blank pages",
    "metadata": "Inspect hidden data", "strip-hidden": "Strip hidden data",
    "audit-redactions": "Audit redactions", "protect": "Protect with password",
    "unlock": "Unlock PDF", "redact": "Redact content", "watermark": "Watermark",
    "header-footer": "Header / footer", "bookmarks": "List bookmarks",
    "bookmark-add": "Add bookmark", "comment": "Add comment",
    "attachment-add": "Add attachment", "hyperlink": "Add hyperlink",
    "set-info": "Document properties", "export-images": "Export page images",
    "accessibility-check": "Accessibility check",
}

FAMILIES = [
    {"id": "organize", "label": "Organize"},
    {"id": "security", "label": "Privacy & security"},
    {"id": "markup", "label": "Edit & markup"},
    {"id": "convert", "label": "Convert & export"},
]


def field(name, label, type="text", default=None, options=None):
    return {"name": name, "label": label, "type": type, "default": default, "options": options or []}


FIELDS = {
    "every": field("every", "Pages per part", "number", 1),
    "before": field("before", "Before page", "number", None),
    "pages": field("pages", "Pages (e.g. 1,3-5)", "text", ""),
    "separate": field("separate", "Separate files", "select", "false", ["true", "false"]),
    "degrees": field("degrees", "Degrees", "select", "90", ["90", "180", "270"]),
    "subset": field("subset", "Pages", "text", ""),
    "open_password": field("open_password", "Password to open", "password", ""),
    "permissions_password": field("permissions_password", "Owner password", "password", ""),
    "password": field("password", "Password", "password", ""),
    "permissions": field("permissions", "Permissions", "text", ""),
    "find": field("find", "Text to find", "text", ""),
    "words": field("words", "Words", "text", ""),
    "whole_pages": field("whole_pages", "Whole pages", "select", "false", ["true", "false"]),
    "overlay": field("overlay", "Overlay text", "text", ""),
    "text": field("text", "Text", "text", ""),
    "behind": field("behind", "Behind page content", "select", "false", ["true", "false"]),
    "opacity": field("opacity", "Opacity", "number", 0.3),
    "title": field("title", "Title", "text", ""),
    "parent": field("parent", "Parent bookmark", "text", ""),
    "page": field("page", "Page", "number", 1),
    "contents": field("contents", "Comment", "textarea", ""),
    "type": field("type", "Comment type", "select", "note", ["note", "highlight", "underline", "strikeout", "stamp"]),
    "name": field("name", "Attachment name", "text", ""),
    "rect": field("rect", "Rectangle (x,y,w,h)", "text", ""),
    "url": field("url", "URL", "text", ""),
    "author": field("author", "Author", "text", ""),
    "subject": field("subject", "Subject", "text", ""),
    "keywords": field("keywords", "Keywords", "text", ""),
    "folder": field("folder", "Folder", "text", ""),
    "format": field("format", "Image format", "select", "png", ["png", "jpeg", "tiff"]),
    "categories": field("categories", "Categories", "text", ""),
}

FAMILY_BY_ID = {
    "merge": "organize", "split": "organize", "extract-pages": "organize",
    "delete-pages": "organize", "reorder-pages": "organize", "rotate": "organize",
    "reverse": "organize", "insert-blank": "organize",
    "metadata": "security", "strip-hidden": "security", "audit-redactions": "security",
    "protect": "security", "unlock": "security", "redact": "security",
    "watermark": "markup", "header-footer": "markup", "bookmarks": "markup",
    "bookmark-add": "markup", "comment": "markup", "attachment-add": "markup",
    "hyperlink": "markup", "set-info": "markup",
    "export-images": "convert", "accessibility-check": "convert",
}


def _config(key, default=None):
    return frappe.conf.get(key, default)


def _cli():
    return _config("pdfcraft_cli", DEFAULT_CLI)


@frappe.whitelist()
def get_catalog():
    tools = []
    for tool_id, (_, fields, inputs, _, _) in TOOLS.items():
        if tool_id in TRUSTED_TOOLS and not _config("pdfcraft_trusted_tools", False):
            continue
        tools.append({
            "id": tool_id,
            "label": LABELS.get(tool_id, tool_id.replace("-", " ").title()),
            "family": FAMILY_BY_ID[tool_id],
            "inputs": inputs,
            "fields": [FIELDS[name] for name in fields if name in FIELDS],
            "chained": False,
        })
    return {"families": FAMILIES, "tools": tools, "max_mb": int(_config("pdfcraft_max_mb", MAX_UPLOAD_MB))}


def _readable(name):
    doc = frappe.get_doc("File", name)
    if not user_has_permission(doc, "read"):
        frappe.throw("You do not have access to this file.", frappe.PermissionError)
    return doc


def _bytes_for(name, root):
    doc = _readable(name)
    content = doc.get_content()
    if isinstance(content, str):
        content = content.encode()
    limit = int(_config("pdfcraft_max_mb", MAX_UPLOAD_MB)) * 1024 * 1024
    if len(content) > limit:
        frappe.throw("That file is too large for PDF tools.", frappe.ValidationError)
    file_name = doc.file_name or name
    path = Path(root) / file_name
    path.write_bytes(content)
    return file_name


def _typed(value):
    """Front-end option values arrive as strings; restore their JSON types."""
    if isinstance(value, str):
        if value in ("true", "false"):
            return value == "true"
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _run_script(root, steps):
    """One CLI process, one in-memory document session."""
    script = Path(root) / "steps.json"
    script.write_text(json.dumps(steps))
    command = [_cli(), "run", "--script", str(script), "--root", str(root)]
    try:
        result = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as error:
        frappe.throw(f"The PDF tool could not run: {error}", frappe.ValidationError)
    if result.returncode != 0:
        message = (result.stderr or result.stdout or "unknown error").strip().splitlines()[-1]
        frappe.throw(f"PDF tool failed: {message[:400]}", frappe.ValidationError)
    try:
        return json.loads(result.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {}


def _store(file_name, data, parent=None):
    parent = parent or get_user_folder().name
    file_name = get_new_file_name(file_name, parent)
    mime = mimetypes.guess_type(file_name)[0] or "application/octet-stream"
    manager = FileManager()
    drive_file = create_drive_file(
        file_name, parent, get_file_type(mime),
        lambda entity: "/" + str(manager.get_disk_path(entity)),
        mime, len(data),
    )
    uploads = Path(frappe.get_site_path("private", "files"), ".uploads")
    uploads.mkdir(parents=True, exist_ok=True)
    scratch = uploads / f"pdfcraft-{frappe.generate_hash(length=8)}-{file_name}"
    scratch.write_bytes(data)
    manager.upload_file(scratch, drive_file, False)
    try:
        update_file_size(parent, len(data))
    except Exception:  # noqa: BLE001 - folder size is best effort
        pass
    frappe.db.commit()
    return drive_file


@frappe.whitelist()
def save_bytes(name: str, data: str, parent: str = None):
    """Save a PDF produced by pdfcraft's in-page workbench into Drive."""
    import base64

    if frappe.session.user == "Guest":
        frappe.throw("Sign in to use PDF tools.", frappe.PermissionError)
    if parent:
        parent_doc = frappe.get_doc("File", parent)
        if not user_has_permission(parent_doc, "upload"):
            frappe.throw("You cannot add files to that folder.", frappe.PermissionError)
    content = base64.b64decode(data)
    limit = int(_config("pdfcraft_max_mb", MAX_UPLOAD_MB)) * 1024 * 1024
    if len(content) > limit:
        frappe.throw("That file is too large for PDF tools.", frappe.ValidationError)
    saved = _store(name or "document.pdf", content, parent)
    return {"name": saved.name, "file_name": saved.file_name}


@frappe.whitelist()
def run(tool: str, files: str = None, options: str = None, parent: str = None):
    if frappe.session.user == "Guest":
        frappe.throw("Sign in to use PDF tools.", frappe.PermissionError)
    item = TOOLS.get(tool)
    if not item:
        frappe.throw("Unknown tool.", frappe.ValidationError)
    if tool in TRUSTED_TOOLS and not _config("pdfcraft_trusted_tools", False):
        frappe.throw("This tool is not enabled on this site.", frappe.PermissionError)
    upstream, fields, inputs, needs_doc, many = item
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
    if parent:
        parent_doc = frappe.get_doc("File", parent)
        if not user_has_permission(parent_doc, "upload"):
            frappe.throw("You cannot add files to that folder.", frappe.PermissionError)

    with tempfile.TemporaryDirectory(prefix="pdfcraft-") as root:
        written = [_bytes_for(name, root) for name in names]
        options = {}
        for name in fields:
            value = opts.get(name)
            if value not in (None, ""):
                options[name] = _typed(value)
        if tool == "split":
            options["out_dir"] = "parts"
            steps = [
                {"tool": "doc_open", "args": {"path": written[0]}},
                {"tool": upstream, "args": {"doc": 1, **options}},
            ]
            _run_script(root, steps)
            parts = sorted((Path(root) / "parts").glob("*.pdf")) if (Path(root) / "parts").is_dir() else []
            if not parts:
                frappe.throw("The split produced no PDF files.", frappe.ValidationError)
            if len(parts) == 1:
                data = parts[0].read_bytes()
                result_name = f"{tool}-result.pdf"
            else:
                buffer = io.BytesIO()
                with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
                    for part in parts:
                        archive.write(part, part.name)
                data = buffer.getvalue()
                result_name = f"{tool}-result.zip"
        else:
            if many:
                steps = [{"tool": upstream, "args": {"paths": written, "out": "result.pdf", **options}}]
            else:
                steps = [
                    {"tool": "doc_open", "args": {"path": written[0]}},
                    {"tool": upstream, "args": {"doc": 1, **options}},
                    {"tool": "doc_save", "args": {"doc": 1, "path": "result.pdf"}},
                ]
            _run_script(root, steps)
            result_path = Path(root) / "result.pdf"
            if not result_path.exists():
                frappe.throw("The tool did not produce a PDF.", frappe.ValidationError)
            data = result_path.read_bytes()
            result_name = f"{tool}-result.pdf"

    saved = _store(result_name, data, parent)
    frappe.logger("pdf").info("tool=%s user=%s inputs=%s result=%s", tool, frappe.session.user, names, saved.name)
    return {
        "name": saved.name,
        "file_name": saved.file_name,
        "url": "/api/method/suite.drive.api.files.get_file_content"
        f"?entity_name={saved.name}&trigger_download=0",
    }
