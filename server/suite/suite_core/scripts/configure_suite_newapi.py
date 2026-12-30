import frappe
import os

frappe.init(site=os.environ["HO_SITE"])
frappe.connect()

doc = frappe.get_doc("Suite AI Settings", "Suite AI Settings")
doc.enabled = 1
doc.gateway_url = "http://suite-ai-1:3000"
doc.model = "gemini-3.5-flash"
doc.monthly_budget_usd = 10
# The real key is written by provision_newapi.py; never replace it with a
# placeholder when this settings script is re-run.
if not doc.get_password("gateway_key", raise_exception=False):
	doc.set("gateway_key", "GATEWAY_KEY_PLACEHOLDER")
doc.save(ignore_permissions=True)
frappe.db.commit()
print("suite ai settings updated", doc.model, doc.gateway_url)
