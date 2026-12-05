"""Print a JSON map of enabled Suite users with a mailbox app password."""
import frappe
import json

frappe.init(site="desk.hackabi.com", sites_path="/home/frappe/frappe-bench/sites")
frappe.connect()

out = {}
for row in frappe.get_all("User", filters={"enabled": 1}, fields=["name"]):
    name = frappe.db.get_value("User Settings", {"user": row.name}, "name")
    if not name:
        continue
    doc = frappe.get_doc("User Settings", name, ignore_permissions=True)
    password = doc.get_password("app_password", raise_exception=False)
    if password:
        out[row.name] = password

print(json.dumps(out))
