"""Unit tests for the tenant context helpers (no Frappe install needed)."""

from __future__ import annotations

import json
import sys
import types
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "server"))


class _Conf(dict):
    def get(self, key, default=None):
        return super().get(key, default)


def _install_frappe_stub(conf: dict) -> None:
    fake = types.ModuleType("frappe")
    fake.conf = _Conf(conf)

    def get_url():
        return "https://tenant-a.localtest.me"

    fake.local = types.SimpleNamespace(site="tenant-a.localtest.me")
    utils = types.ModuleType("frappe.utils")
    utils.get_url = get_url
    fake.utils = utils
    sys.modules["frappe"] = fake
    sys.modules["frappe.utils"] = utils
    # Re-import the module under test so it binds the fresh stub.
    sys.modules.pop("suite.suite_core.tenant_context", None)


class TenantContextTest(unittest.TestCase):
    def test_domains_come_from_site_url_and_config(self):
        _install_frappe_stub({"tenant_domains": "tenant-b.localtest.me, tenant-c.localtest.me"})
        from suite.suite_core.tenant_context import allowed_origins, tenant_domains

        self.assertEqual(
            tenant_domains(),
            ["tenant-a.localtest.me", "tenant-b.localtest.me", "tenant-c.localtest.me"],
        )
        self.assertEqual(
            allowed_origins(),
            [f"https://{host}" for host in tenant_domains()],
        )

    def test_runtime_config_has_no_production_host_literal(self):
        _install_frappe_stub({"suite_tymeslot_url": "https://booking.localtest.me/auth/oauth"})
        from suite.suite_core.tenant_context import runtime_config_json

        payload = json.loads(runtime_config_json())
        self.assertEqual(payload["appUrls"]["tymeslot"], "https://booking.localtest.me/auth/oauth")
        self.assertEqual(payload["primaryDomain"], "tenant-a.localtest.me")


if __name__ == "__main__":
    unittest.main()
