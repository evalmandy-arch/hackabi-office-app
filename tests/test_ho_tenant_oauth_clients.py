"""Per-site OAuth client helpers (T0.5), without a bench."""

from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "server"))
sys.path.insert(0, str(REPO / "server" / "ho_tenant"))

_SAVED_MODULES = {name: sys.modules.get(name) for name in ("frappe", "frappe.utils")}

frappe = types.ModuleType("frappe")
frappe.conf = {"tenant_domains": "a.localtest.me, a-alt.localtest.me"}
frappe.local = types.SimpleNamespace(site="a.localtest.me")
frappe.ValidationError = type("ValidationError", (Exception,), {})
frappe.throw = lambda message, exc=None: (_ for _ in ()).throw((exc or Exception)(message))
utils = types.ModuleType("frappe.utils")
utils.get_url = lambda: "https://a.localtest.me"
frappe.utils = utils
sys.modules["frappe"] = frappe
sys.modules["frappe.utils"] = utils

from ho_tenant.oauth_clients import common_config_oauth_keys, redirect_uris  # noqa: E402


def tearDownModule():
    # The stub must not leak into the other test modules in this process.
    for name, module in _SAVED_MODULES.items():
        if module is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = module


class OAuthClientsTest(unittest.TestCase):
    def test_redirect_uris_cover_the_tenant_domains(self):
        self.assertEqual(
            redirect_uris("/auth/oauth/callback"),
            [
                "https://a-alt.localtest.me/auth/oauth/callback",
                "https://a.localtest.me/auth/oauth/callback",
            ],
        )

    def test_raven_scheme_is_filtered_by_default(self):
        saved = frappe.conf["tenant_domains"]
        frappe.conf["tenant_domains"] = "a.localtest.me"
        try:
            uris = redirect_uris("/cb")
            self.assertNotIn("raven.thecommit.company://oauth", uris)
        finally:
            frappe.conf["tenant_domains"] = saved

    def test_flow_enforcement_is_registered_as_after_migrate(self):
        hooks = (REPO / "server" / "ho_tenant" / "ho_tenant" / "hooks.py").read_text(encoding="utf-8")
        self.assertIn('after_migrate = "ho_tenant.setup.enforce_flow_guest_access_off"', hooks)

    def test_common_config_oauth_keys_are_reported(self):
        self.assertEqual(
            common_config_oauth_keys({"oauth_client_id": "x", "db_host": "db", "google_oauth_client_secret": "y"}),
            ["google_oauth_client_secret", "oauth_client_id"],
        )
        self.assertEqual(common_config_oauth_keys({"db_host": "db"}), [])


if __name__ == "__main__":
    unittest.main()
