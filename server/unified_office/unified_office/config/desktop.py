from frappe import _

def get_data():
    return [{"label": _("Unified Office"), "items": [
        {"type": "doctype", "name": "Office Document", "label": _("Office Documents")},
        {"type": "doctype", "name": "Office Signing Envelope", "label": _("Signing Envelopes")},
    ]}]
