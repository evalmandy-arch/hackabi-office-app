from frappe.model.document import Document


class SuiteAIUserKey(Document):
    """One encrypted provider key per user. Only the whitelisted API reads it."""
