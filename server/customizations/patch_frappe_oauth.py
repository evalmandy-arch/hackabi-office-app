"""Patch Frappe's OAuth2 authorize redirect to honour the TLS-terminating proxy.

The frontend nginx terminates TLS and forwards X-Forwarded-Proto: https, while
Frappe sees plain HTTP from the proxy and would build an http:// redirect_uri.
Idempotent; fails loudly when the upstream anchor is missing.
"""

from pathlib import Path
import os
import sys

bench = Path(os.environ.get("BENCH_DIR", "/home/frappe/frappe-bench"))
path = bench / "apps/frappe/frappe/integrations/oauth2.py"
text = path.read_text(encoding="utf-8")

if "def authorize" not in text:
    sys.exit(f"oauth2.py: authorize() not found in {path}")
if "X-Forwarded-Proto" in text.split("def authorize", 1)[1][:600]:
    print("oauth2.py: X-Forwarded-Proto redirect already patched")
    sys.exit(0)

old = "\t\tredirect_to = frappe.request.url\n\t\tif request_data:\n"
new = (
    "\t\tredirect_to = frappe.request.url\n"
    '\t\tif frappe.get_request_header("X-Forwarded-Proto") == "https":\n'
    '\t\t\tredirect_to = redirect_to.replace("http://", "https://", 1)\n'
    "\t\tif request_data:\n"
)
if old not in text:
    sys.exit(f"oauth2.py: redirect anchor not found in {path}")
path.write_text(text.replace(old, new, 1), encoding="utf-8")
print("oauth2.py: patched authorize() to honour X-Forwarded-Proto")
