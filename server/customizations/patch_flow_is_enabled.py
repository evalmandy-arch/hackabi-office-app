"""Bake guest access to Frappe 16.64's Flow availability endpoint.

`/suite` is a public launcher page; it asks
`frappe.flow.api.api.is_enabled` (GET) whether the Assistant tile should be
shown. Frappe 16.64 ships that method as `@frappe.whitelist(methods=["GET"])`
(allow_guest=False), so a logged-out visitor gets a 403 and the launcher hides
Assistant. The method only returns the boolean from `flow_is_enabled()` — no
user data, no state change, no auto-approval — so allowing guests is safe and
matches the Option B contract.

Idempotent; fails the image build if the upstream anchor drifts.
"""

from pathlib import Path
import sys

bench = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/frappe/frappe-bench")
path = bench / "apps/frappe/frappe/flow/api/api.py"
if not path.is_file():
    print("flow/api/api.py absent; skipping")
    sys.exit(0)

text = path.read_text(encoding="utf-8")
old = '@frappe.whitelist(methods=["GET"])\ndef is_enabled()'
new = '@frappe.whitelist(allow_guest=True, methods=["GET"])\ndef is_enabled()'
if old in text:
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print("flow/api/api.py: allow_guest=True on is_enabled()")
elif new in text:
    print("flow/api/api.py: is_enabled() already guest-whitelisted")
else:
    sys.exit(f"flow/api/api.py: is_enabled() whitelist anchor not found in {path}")
