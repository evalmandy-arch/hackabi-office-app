# Copyright (c) 2026, Hackabi LTD and contributors
# Small helper that remembers which Drive file a Writer document was imported
# from, so tapping "Edit in Writer" again reopens that document instead of
# importing the same .docx into a second copy.
import frappe

from suite.drive.api.permissions import user_has_permission


def _writer_file_for(document: str) -> str | None:
    """The File row the editor route uses for a Writer Document."""
    return frappe.db.get_value(
        "File",
        {"content_docname": document, "content_doctype": "Writer Document"},
        "name",
    )


def _allowed(entity: str | None, ptype: str) -> bool:
    """Drive's own permission check. Frappe's generic File permissions do not
    know about Drive shares, so a file shared with the user looks unreadable."""
    if not entity:
        return False
    try:
        return bool(user_has_permission(entity, ptype))
    except Exception:
        return False


@frappe.whitelist()
def find_imported_document(source_file: str) -> str | None:
    if not _allowed(source_file, "read"):
        return None

    document = frappe.db.get_value("Writer Document", {"source_file": source_file}, "name")
    if not document:
        return None

    file = _writer_file_for(document)
    if not _allowed(file, "read"):
        return None
    return file


@frappe.whitelist()
def remember_import(source_file: str, document: str) -> None:
    if not _allowed(source_file, "read") or not _allowed(document, "write"):
        return

    name = frappe.db.get_value("File", document, "content_docname")
    if not name or not frappe.db.exists("Writer Document", name):
        return

    frappe.db.set_value(
        "Writer Document", name, "source_file", source_file, update_modified=False
    )
    frappe.db.commit()
