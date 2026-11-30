import frappe

frappe.init(site="desk.hackabi.com")
frappe.connect()

doc = frappe.get_doc("Suite AI Settings", "Suite AI Settings")
doc.enabled = 1
doc.gateway_url = "http://suite-ai-1:3000"
doc.model = "gemini-3.5-flash"
doc.monthly_budget_usd = 10
doc.set("gateway_key", "GATEWAY_KEY_PLACEHOLDER")
doc.save(ignore_permissions=True)
frappe.db.commit()
print("suite ai settings updated", doc.model, doc.gateway_url)
