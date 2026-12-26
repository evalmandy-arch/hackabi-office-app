"""Collaboration grant tests (T0.4), without a bench.

A stub `frappe` module stands in for the framework; the keys are real Ed25519
keys from `cryptography`, so the signature check is the real one.
"""

from __future__ import annotations

import base64
import json
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "server" / "ho_tenant"))


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def key() -> tuple[Ed25519PrivateKey, str]:
    private = Ed25519PrivateKey.generate()
    der = private.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return private, b64url(der)


PermissionErrorStub = type("PermissionError", (Exception,), {})
ValidationErrorStub = type("ValidationError", (Exception,), {})


class Doc:
    def __init__(self, allowed=True):
        self.allowed = allowed
        self.checked = []

    def check_permission(self, permission):
        self.checked.append(permission)
        if not self.allowed:
            raise PermissionErrorStub(f"no {permission}")


class CollabGrantTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kid, cls.private, cls.der = "k1", *key()
        cls.kid2, cls.private2, cls.der2 = "k2", *key()
        cls.conf: dict = {}
        cls.holder = {"doc": Doc()}
        frappe = types.ModuleType("frappe")
        frappe.conf = cls.conf
        frappe.session = SimpleNamespace(user="ada@example.com")
        frappe.utils = SimpleNamespace(get_url=lambda: "https://a.localtest.me")
        frappe.ValidationError = ValidationErrorStub
        frappe.PermissionError = PermissionErrorStub

        def throw(message, exc=None):
            raise (exc or Exception)(message)

        frappe.throw = throw
        frappe.db = SimpleNamespace(
            get_single_value=lambda doctype, field: None,
            get_value=lambda doctype, name, field: "Ada Lovelace",
        )
        frappe.whitelist = lambda *a, **k: (lambda fn: fn)
        frappe.get_doc = lambda doctype, name: cls.holder["doc"]
        sys.modules["frappe"] = frappe
        cls.frappe = frappe
        from ho_tenant import collab

        cls.collab = collab

    def setUp(self):
        self.doc = Doc()
        self.holder["doc"] = self.doc
        self.conf.clear()
        self.conf.update(
            {
                "tenant_id": "t_tenant_a",
                "collab_signing_keys": json.dumps({self.kid: self.der, self.kid2: self.der2}),
                "collab_signing_kid": self.kid,
            }
        )
        self.frappe.session.user = "ada@example.com"

    def verify(self, token: str, kid: str | None = None) -> dict:
        header, payload, signature = token.split(".")
        public = (self.private if kid in (None, self.kid) else self.private2).public_key()
        public.verify(base64.urlsafe_b64decode(signature + "=="), f"{header}.{payload}".encode())
        return json.loads(base64.urlsafe_b64decode(payload + "=="))

    def test_grant_has_the_required_claims_and_lifetime(self):
        claims = self.verify(self.collab.issue_grant("Drive File", "file-1", "read"))
        self.assertEqual(claims["tid"], "t_tenant_a")
        self.assertEqual(claims["site"], "https://a.localtest.me")
        self.assertEqual(claims["sub"], "ada@example.com")
        self.assertEqual(claims["doc"], "Drive File:file-1")
        self.assertEqual(claims["mode"], "read")
        self.assertEqual(claims["kid"], "k1")
        self.assertTrue(claims["jti"])
        self.assertTrue(60 <= claims["exp"] - claims["iat"] <= 120)
        self.assertEqual(self.doc.checked, ["read"])
        # Claims the native relay binary needs (docs/COLLAB-BINARY-CONTRACT.md).
        self.assertEqual(claims["aud"], "https://a.localtest.me/collab/rooms/t_tenant_a:Drive File:file-1")
        self.assertEqual(claims["role"], "viewer")
        self.assertEqual(claims["name"], "Ada Lovelace")

    def test_write_grant_is_an_editor_grant(self):
        claims = self.verify(self.collab.issue_grant("Drive File", "file-1", "write"))
        self.assertEqual(claims["role"], "editor")

    def test_write_checks_write_permission(self):
        self.collab.issue_grant("Drive File", "file-1", "write")
        self.assertEqual(self.doc.checked, ["write"])

    def test_permission_denied_issues_nothing(self):
        self.doc.allowed = False
        with self.assertRaises(PermissionErrorStub):
            self.collab.issue_grant("Drive File", "file-1", "write")

    def test_guest_and_bad_mode_are_refused(self):
        with self.assertRaises(ValidationErrorStub):
            self.collab.issue_grant("Drive File", "file-1", "admin")
        self.frappe.session.user = "Guest"
        with self.assertRaises(PermissionErrorStub):
            self.collab.issue_grant("Drive File", "file-1", "read")

    def test_public_keys_cover_both_rotation_keys(self):
        keys = self.collab.public_keys()["t_tenant_a"]
        self.assertEqual(set(keys), {"k1", "k2"})
        for kid, value in keys.items():
            loaded = serialization.load_der_public_key(base64.urlsafe_b64decode(value + "=="))
            expected = (self.private if kid == "k1" else self.private2).public_key()
            self.assertEqual(
                loaded.public_bytes(
                    encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw
                ),
                expected.public_bytes(
                    encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw
                ),
            )

    def test_signing_follows_the_active_kid(self):
        self.conf["collab_signing_kid"] = "k2"
        claims = self.verify(self.collab.issue_grant("Drive File", "file-1", "read"), kid="k2")
        self.assertEqual(claims["kid"], "k2")

    def test_public_keys_expose_no_private_material(self):
        keys = self.collab.public_keys()
        private_material = [self.der, self.der2]
        for _tid, kids in keys.items():
            for _kid, value in kids.items():
                self.assertNotIn(value, private_material)
                self.assertNotIn("PRIVATE", value)
                raw = base64.urlsafe_b64decode(value + "==")
                loaded = serialization.load_der_public_key(raw)  # raises if not public
                self.assertNotIsInstance(loaded, Ed25519PrivateKey)

    def test_cross_language_python_issues_node_verifies(self):
        import shutil
        import subprocess

        node = shutil.which("node")
        if not node:
            self.skipTest("node is not available")

        token = self.collab.issue_grant("Drive File", "file-1", "read")
        header, payload, signature = token.split(".")
        claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
        public = b64url(
            self.private.public_key().public_bytes(
                encoding=serialization.Encoding.DER,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )
        other = b64url(
            key()[0]
            .public_key()
            .public_bytes(
                encoding=serialization.Encoding.DER,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )

        def run(token, tenant="t_tenant_a", public_key=public):
            payload = json.dumps(
                {
                    "token": token,
                    "tenantId": tenant,
                    "publicKeys": {"t_tenant_a": {"k1": public_key}},
                    "now": claims["iat"] + 10,
                }
            )
            return subprocess.run(
                [node, str(REPO / "scripts" / "ci" / "verify_grant_cli.mjs"), payload],
                capture_output=True,
                text=True,
            )

        accepted = run(token)
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
        self.assertIn("ACCEPTED", accepted.stdout)

        tampered_claims = dict(claims, sub="mallory@example.com")
        tampered = f"{header}.{b64url(json.dumps(tampered_claims).encode())}.{signature}"
        self.assertIn("bad_signature", run(tampered).stdout)

        self.assertIn("tenant_mismatch", run(token, tenant="t_tenant_b").stdout)
        self.assertIn("bad_signature", run(token, public_key=other).stdout)


if __name__ == "__main__":
    unittest.main()
