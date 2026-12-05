"""Print a JSON map of enabled Suite users with a mailbox app password."""
import frappe
import json

frappe.init(site="desk.hackabi.com", sites_path="/home/frappe/frappe-bench/sites")
frappe.connect()

out = {}
for row in frappe.get_all("User", filters={"enabled": 1}, fields=["name", "full_name"]):
    name = frappe.db.get_value("User Settings", {"user": row.name}, "name")
    if not name:
        continue
    doc = frappe.get_doc("User Settings", name, ignore_permissions=True)
    email = row.name
    full_name = row.full_name or email.split("@")[0]
    password = doc.get_password("app_password", raise_exception=False)
    timezone = frappe.db.get_value("User", row.name, "time_zone") or "Africa/Lagos"
    if password:
        out[row.name] = {"password": password, "full_name": full_name, "timezone": timezone}

print(json.dumps(out))
