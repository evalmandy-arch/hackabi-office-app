import os

import frappe

frappe.init(site="office.internal", sites_path=".")
frappe.connect()
token = os.environ.get("HO_FLOW_ADAPTER_TOKEN", "")
if not token:
    raise SystemExit("HO_FLOW_ADAPTER_TOKEN not set")
doc = frappe.get_single("Suite AI Settings")
doc.enabled = 1
doc.gateway_url = "http://ho-flow-ai-adapter:4010"
doc.model = "GLM-4.7-Flash"
doc.mcp_enabled = 1
# Single AI architecture: Flow is the only AI path; no personal keys.
doc.allow_user_byok = 0
doc.gateway_key = token
doc.save(ignore_permissions=True)
frappe.db.commit()
print("Suite AI Settings -> Flow Option B adapter configured; model=", doc.model)
