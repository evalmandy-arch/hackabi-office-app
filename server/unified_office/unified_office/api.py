import json
import frappe
from frappe import _
from frappe.utils import now_datetime
from unified_office.permissions import require_document_access


@frappe.whitelist()
def get_bootstrap():
    if frappe.session.user == "Guest":
        frappe.throw(_("Login required"), frappe.PermissionError)
    user = frappe.get_doc("User", frappe.session.user)
    return {"user": frappe.session.user, "full_name": user.full_name or frappe.session.user, "app_name": "Unified Office"}


@frappe.whitelist()
def list_documents():
    if frappe.session.user == "Guest":
        frappe.throw(_("Login required"), frappe.PermissionError)
    names = frappe.get_list("Office Document", fields=["name", "title", "document_type", "modified"], order_by="modified desc", limit_page_length=50)
    return names


@frappe.whitelist()
def create_document(title, document_type="rich"):
    if frappe.session.user == "Guest":
        frappe.throw(_("Login required"), frappe.PermissionError)
    if document_type not in ("rich", "sheet", "canvas"):
        frappe.throw(_("Unsupported document type"))
    doc = frappe.get_doc({
        "doctype": "Office Document", "title": title or "Untitled",
        "document_type": document_type, "content_json": "{}", "content_html": ""
    })
    doc.insert()
    return {"name": doc.name, "title": doc.title, "document_type": doc.document_type}


@frappe.whitelist()
def get_document(name):
    doc = frappe.get_doc("Office Document", name)
    require_document_access(doc, write=False)
    return {"name": doc.name, "title": doc.title, "document_type": doc.document_type,
            "content_json": doc.content_json or "{}", "content_html": doc.content_html or "", "modified": str(doc.modified)}


@frappe.whitelist()
def save_document(name, content_json, content_html=""):
    doc = frappe.get_doc("Office Document", name)
    require_document_access(doc, write=True)
    # Bound payload size; format-specific validation belongs in each editor adapter.
    if len(content_json or "") > 20_000_000 or len(content_html or "") > 20_000_000:
        frappe.throw(_("Document payload exceeds the allowed size"))
    try:
        json.loads(content_json or "{}")
    except (TypeError, ValueError):
        frappe.throw(_("Invalid document JSON"))
    doc.content_json = content_json or "{}"
    doc.content_html = content_html or ""
    doc.last_saved_at = now_datetime()
    doc.save()
    return {"name": doc.name, "title": doc.title, "document_type": doc.document_type, "modified": str(doc.modified)}


@frappe.whitelist()
def create_signing_envelope(file_name, signers_json):
    # Metadata-only route; this starter performs no signing.
    frappe.throw(_("Signing is disabled until an audited signing adapter is configured."), frappe.ValidationError)
