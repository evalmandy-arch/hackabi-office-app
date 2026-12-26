"""Unit tests for the tenant context helpers (no Frappe install needed).

Two simulated site configs prove the helpers are per-site: nothing is a
module-level constant. The CI site smoke exercises the same helpers on a real
bench (see the release-verify job in .github/workflows/container.yml).
"""

from __future__ import annotations

import json
import sys
import types
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "server"))

SITE_A = {
    "site": "a.localtest.me",
    "url": "https://a.localtest.me",
    "config": {
        "tenant_domains": "a.localtest.me, a-alt.localtest.me",
        "suite_primary_domain": "a.localtest.me",
        "suite_booking_url": "https://booking-a.localtest.me/auth/oauth",
        "suite_native_app_hosts": "booking-a.localtest.me",
    },
}
SITE_B = {
    "site": "b.localtest.me",
    "url": "https://b.localtest.me",
    "config": {
        "tenant_domains": "b.localtest.me",
        "suite_primary_domain": "b.localtest.me",
        "suite_booking_url": "https://booking-b.localtest.me/auth/oauth",
        # A legacy site may still have the old key: read but never rewrite it.
        "suite_tymeslot_url": "https://legacy.localtest.me/auth/oauth",
    },
}


def install_site(site: dict) -> None:
    """Install a fresh Frappe stub representing one site's config."""
    fake = types.ModuleType("frappe")
    fake.conf = dict(site["config"])
    fake.local = types.SimpleNamespace(site=site["site"])
    utils = types.ModuleType("frappe.utils")
    utils.get_url = lambda: site["url"]
    fake.utils = utils
    sys.modules["frappe"] = fake
    sys.modules["frappe.utils"] = utils
    sys.modules.pop("suite.suite_core.tenant_context", None)


class TenantContextTest(unittest.TestCase):
    def test_domains_and_origins_follow_each_site(self):
        install_site(SITE_A)
        from suite.suite_core.tenant_context import allowed_origins, tenant_domains

        self.assertEqual(
            tenant_domains(), ["a-alt.localtest.me", "a.localtest.me"]
        )
        self.assertEqual(
            allowed_origins(),
            ["https://a-alt.localtest.me", "https://a.localtest.me"],
        )

        install_site(SITE_B)
        from suite.suite_core.tenant_context import allowed_origins as origins_b
        from suite.suite_core.tenant_context import tenant_domains as domains_b

        self.assertEqual(domains_b(), ["b.localtest.me"])
        self.assertEqual(origins_b(), ["https://b.localtest.me"])
        # No cross-site leakage between the two configs.
        self.assertFalse(any("a.localtest.me" in origin for origin in origins_b()))

    def test_primary_domain_is_the_sites_own(self):
        install_site(SITE_A)
        from suite.suite_core.tenant_context import primary_domain

        self.assertEqual(primary_domain(), "a.localtest.me")
        install_site(SITE_B)
        from suite.suite_core.tenant_context import primary_domain as primary_b

        self.assertEqual(primary_b(), "b.localtest.me")

    def test_runtime_config_carries_the_sites_own_app_urls(self):
        install_site(SITE_A)
        from suite.suite_core.tenant_context import runtime_config_json

        payload_a = json.loads(runtime_config_json())
        install_site(SITE_B)
        from suite.suite_core.tenant_context import runtime_config_json as runtime_b

        payload_b = json.loads(runtime_b())
        self.assertEqual(payload_a["appUrls"]["booking"], SITE_A["config"]["suite_booking_url"])
        self.assertEqual(payload_b["appUrls"]["booking"], SITE_B["config"]["suite_booking_url"])
        self.assertNotIn("tymeslot", payload_a["appUrls"])
        self.assertNotIn("tymeslot", payload_b["appUrls"])
        self.assertEqual(payload_a["nativeAppHosts"], ["booking-a.localtest.me"])
        self.assertEqual(payload_b["nativeAppHosts"], [])
        self.assertEqual(payload_a["primaryDomain"], "a.localtest.me")
        self.assertEqual(payload_b["primaryDomain"], "b.localtest.me")

    def test_legacy_booking_key_is_a_read_only_fallback(self):
        # A site with only the old key still gets a booking URL, but the old key
        # is never emitted into public_config.
        install_site({
            "site": "legacy.localtest.me",
            "url": "https://legacy.localtest.me",
            "config": {"suite_tymeslot_url": "https://booking.legacy.localtest.me/auth"},
        })
        from suite.suite_core.tenant_context import runtime_config_json

        payload = json.loads(runtime_config_json())
        self.assertEqual(payload["appUrls"]["booking"], "https://booking.legacy.localtest.me/auth")
        self.assertNotIn("tymeslot", payload["appUrls"])

    def test_oauth_redirect_uris_cover_every_domain(self):
        install_site(SITE_A)
        from suite.suite_core.tenant_context import oauth_redirect_uris

        uris = oauth_redirect_uris("/auth/oauth/callback")
        self.assertEqual(
            uris,
            [
                "https://a-alt.localtest.me/auth/oauth/callback",
                "https://a.localtest.me/auth/oauth/callback",
            ],
        )
        # A bare path is normalised the same way.
        self.assertEqual(oauth_redirect_uris("auth/oauth/callback"), uris)

    def test_oauth_redirect_uris_follow_a_domain_change(self):
        install_site({**SITE_A, "config": {**SITE_A["config"], "tenant_domains": "new.localtest.me"}})
        from suite.suite_core.tenant_context import oauth_redirect_uris

        self.assertEqual(
            oauth_redirect_uris("/auth/oauth/callback"),
            [
                "https://a.localtest.me/auth/oauth/callback",
                "https://new.localtest.me/auth/oauth/callback",
            ],
        )

    def test_no_host_literal_in_the_module(self):
        # The helpers themselves must not contain a production hostname.
        source = (REPO / "server" / "suite" / "suite_core" / "tenant_context.py").read_text(
            encoding="utf-8"
        )
        for host in ("hackabi.com", "desk.hackabi.com", "office.hackabi.com"):
            self.assertNotIn(host, source)


if __name__ == "__main__":
    unittest.main()
