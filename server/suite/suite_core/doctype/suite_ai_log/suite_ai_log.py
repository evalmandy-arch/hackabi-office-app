from frappe.model.document import Document


class SuiteAILog(Document):
    """Metadata-only audit record for AI calls (never message content)."""
