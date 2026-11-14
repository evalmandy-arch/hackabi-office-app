import frappe


def require_document_access(doc, write=False):
    # Use the DocType permission engine, including role and if_owner rules.
    doc.check_permission("write" if write else "read")
