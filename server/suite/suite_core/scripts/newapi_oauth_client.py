import frappe
import json
import secrets
from pathlib import Path
import os

frappe.init(site=os.environ["HO_SITE"])
frappe.connect()

REDIRECT = os.environ.get("HO_OIDC_REDIRECT") or f"{frappe.utils.get_url()}/ai/oauth/oidc"
name = "New API Suite"
if frappe.db.exists("OAuth Client", {"app_name": name}):
    doc = frappe.get_doc("OAuth Client", {"app_name": name})
    doc.redirect_uris = REDIRECT
    doc.default_redirect_uri = REDIRECT
    doc.save(ignore_permissions=True)
else:
    frappe.get_doc({
        "doctype": "OAuth Client",
        "app_name": name,
        "client_id": secrets.token_hex(5) + "k",
        "client_secret": secrets.token_hex(16),
        "redirect_uris": REDIRECT,
        "default_redirect_uri": REDIRECT,
        "scopes": "openid profile email",
        "grant_type": "Authorization Code",
        "response_type": "Code",
        "skip_authorization": 1,
    }).insert(ignore_permissions=True)
frappe.db.commit()

rows = frappe.get_all("OAuth Client", filters={"app_name": name}, pluck="name")
for extra in rows[1:]:
    frappe.delete_doc("OAuth Client", extra, ignore_permissions=True, force=True)
frappe.db.commit()

row = frappe.db.get_value(
    "OAuth Client", {"app_name": name}, ["client_id", "client_secret"], as_dict=True
)
Path("/tmp/newapi-oauth.json").write_text(json.dumps(row), encoding="utf-8")
print("oauth client ready")
