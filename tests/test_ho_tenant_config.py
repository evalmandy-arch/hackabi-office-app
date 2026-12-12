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
    generate_agent_secret,
    if_none_match,
    is_fresh,
    private_payload,
    public_payload,
    should_throttle,
    sign,
    timestamp_is_fresh,
    validate_config,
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


class ValidationRejectionTest(unittest.TestCase):
    def test_valid_payload(self):
        payload = {
            "tenant_id": "t_abc123def456",
            "tenant_name": "Acme",
            "branding": {"primary": "#123456", "logo": "/files/logo.png"},
            "app_urls": {"tymeslot": "https://booking.localtest.me/auth"},
            "enabled_apps": ["drive", "sheets"],
        }
        self.assertEqual(validate_config(payload), [])

    def test_rejects_bad_colour(self):
        errors = validate_config({"branding": {"primary": "red; background:url(javascript:1)"}})
        self.assertTrue(any("invalid colour" in error for error in errors))

    def test_rejects_internal_or_insecure_urls(self):
        for url in ("http://a.localtest.me/x", "https://backend/x", "https://suite-ai-1:3000",
                    "https://127.0.0.1/x", "javascript:alert(1)", "//evil.example"):
            errors = validate_config({"branding": {"logo": url}, "app_urls": {"drive": url}})
            self.assertTrue(errors, f"accepted {url}")

    def test_rejects_unknown_branding_key_and_bad_text(self):
        self.assertTrue(validate_config({"branding": {"evil": "#fff"}}))
        self.assertTrue(validate_config({"tenant_name": "x" * 500}))
        self.assertTrue(validate_config({"tenant_name": "bad\x00name"}))

    def test_rejects_bad_app_ids_and_enabled_apps(self):
        self.assertTrue(validate_config({"app_urls": {"Bad App": "/x"}}))
        self.assertTrue(validate_config({"enabled_apps": "drive"}))

    def test_public_payload_drops_internal_urls(self):
        payload = public_payload({
            "app_urls": json.dumps({"good": "https://app.localtest.me", "bad": "https://backend:8000"}),
            "branding": json.dumps({"logo": "https://suite-ai-1/logo.png", "primary": "#123"}),
            "tenant_domains": "a.localtest.me, backend, 10.0.0.1",
        })
        self.assertEqual(list(payload["app_urls"]), ["good"])
        self.assertNotIn("logo", payload["branding"])
        self.assertEqual(payload["tenant_domains"], ["a.localtest.me"])


class HardeningTest(unittest.TestCase):
    def test_timestamp_window(self):
        self.assertTrue(timestamp_is_fresh(1_000, 1_000))
        self.assertTrue(timestamp_is_fresh(1_000, 1_250))
        self.assertFalse(timestamp_is_fresh(1_000, 1_400))
        self.assertFalse(timestamp_is_fresh(None, 1_000))

    def test_provisioned_secret_is_random_per_tenant(self):
        # No shared master: each site gets its own random secret at provisioning.
        first = generate_agent_secret()
        second = generate_agent_secret()
        self.assertNotEqual(first, second)
        self.assertGreaterEqual(len(first), 40)

    def test_if_none_match(self):
        self.assertTrue(if_none_match('"7"', '"7"'))
        self.assertTrue(if_none_match('W/"6", "7"', '"7"'))
        self.assertTrue(if_none_match("*", '"7"'))
        self.assertFalse(if_none_match('"6"', '"7"'))
        self.assertFalse(if_none_match("", '"7"'))

    def test_limiter_applies_to_failures_only(self):
        self.assertFalse(should_throttle(0, 10))
        self.assertFalse(should_throttle(9, 10))
        self.assertTrue(should_throttle(10, 10))
        # 20 rejected attempts do not change whether a VALID request is allowed:
        # the limiter is only consulted after a request is already rejected.
        self.assertFalse(should_throttle(None, 10))


class UrlHardeningTest(unittest.TestCase):
    def test_rejects_embedded_credentials(self):
        for url in (
            "https://user:pass@app.localtest.me/x",
            "https://user@app.localtest.me/x",
        ):
            self.assertTrue(validate_config({"app_urls": {"drive": url}}), url)

    def test_rejects_ipv6_literals(self):
        for url in ("https://[::1]/x", "https://[fd00::1]:8000/x", "https://[::ffff:127.0.0.1]/x"):
            self.assertTrue(validate_config({"app_urls": {"drive": url}}), url)

    def test_rejects_localhost_variants(self):
        for url in (
            "https://localhost/x",
            "https://app.localhost/x",
            "https://localhost.localdomain/x",
            "https://service.local/x",
            "https://0.0.0.0/x",
            "https://192.168.1.10/x",
            "https://10.1.2.3/x",
            "https://172.16.0.5/x",
        ):
            self.assertTrue(validate_config({"app_urls": {"drive": url}}), url)

    def test_accepts_real_public_urls(self):
        for url in (
            "https://app.acme.example/x",
            "https://booking.localtest.me/auth",
            "/files/logo.png",
        ):
            self.assertEqual(validate_config({"app_urls": {"drive": url}}), [], url)


if __name__ == "__main__":
    unittest.main()
