"""T0.3 tenant-config tests.

Pure functions only (no bench): the guest-endpoint leak test, the stale-version
rule and the signature check. The real DocType behaviour is exercised at the
T0.7 gate on a restored bench.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "server" / "ho_tenant"))

from ho_tenant.config import (  # noqa: E402
    PRIVATE_FIELDS,
    PUBLIC_FIELDS,
    etag,
    is_fresh,
    private_payload,
    public_payload,
    sign,
    verify_signature,
)

SETTINGS = {
    "tenant_id": "t_abc123def456",
    "tenant_name": "Acme",
    "primary_domain": "acme.localtest.me",
    "tenant_domains": "acme.localtest.me, acme2.localtest.me",
    "plan": "business",
    "enabled_apps": json.dumps(["drive", "writer", "sheets"]),
    "app_urls": json.dumps({"tymeslot": "https://booking.acme.localtest.me/auth/oauth"}),
    "native_app_hosts": "booking.acme.localtest.me",
    "feature_flags": json.dumps({"new_ui": True}),
    "branding": json.dumps({"product_name": "Acme Office", "primary": "#123456"}),
    "quotas": json.dumps({"users": 25}),
    "release_channel": "general",
    "config_version": 7,
    "synced_at": "2026-12-12 00:00:00",
}


class PublicConfigLeakTest(unittest.TestCase):
    def test_public_payload_has_exactly_the_public_fields(self):
        payload = public_payload(SETTINGS)
        self.assertEqual(set(payload), set(PUBLIC_FIELDS))

    def test_public_payload_never_leaks_a_private_field(self):
        payload = public_payload(SETTINGS)
        for field in PRIVATE_FIELDS:
            self.assertNotIn(field, payload, f"guest endpoint leaked {field}")
        serialized = json.dumps(payload)
        for secret in ("t_abc123def456", "business", "25", "general", "new_ui"):
            self.assertNotIn(secret, serialized)

    def test_private_payload_adds_the_admin_fields(self):
        payload = private_payload(SETTINGS)
        for field in PRIVATE_FIELDS:
            self.assertIn(field, payload)
        self.assertEqual(payload["quotas"], {"users": 25})

    def test_malformed_json_falls_back_to_defaults(self):
        payload = public_payload({"branding": "{not json", "enabled_apps": None})
        self.assertEqual(payload["branding"], {})
        self.assertEqual(payload["enabled_apps"], [])


class VersionAndSignatureTest(unittest.TestCase):
    def test_stale_version_is_rejected(self):
        self.assertTrue(is_fresh(8, 7))
        self.assertFalse(is_fresh(7, 7))
        self.assertFalse(is_fresh(6, 7))
        self.assertFalse(is_fresh("x", 7))

    def test_signature_round_trip(self):
        body = b'{"config_version": 8}'
        signature = sign(body, "s3cret")
        self.assertTrue(verify_signature(body, signature, "s3cret"))
        self.assertFalse(verify_signature(body, signature, "other"))
        self.assertFalse(verify_signature(body + b" ", signature, "s3cret"))
        self.assertFalse(verify_signature(body, "", "s3cret"))

    def test_etag_is_the_config_version(self):
        self.assertEqual(etag({"config_version": 7}), '"7"')
        self.assertEqual(etag({}), '"0"')


if __name__ == "__main__":
    unittest.main()
