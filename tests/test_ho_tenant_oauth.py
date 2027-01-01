"""Claims added to the suite's OIDC userinfo (Track B).

Runs without a bench: a stub `frappe` module stands in for the framework, and
the core implementation is replaced by a stub that fills the response the way
Frappe's does.
"""

from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "server" / "ho_tenant"))


class User(dict):
    """Like frappe._dict: attribute access over a dict."""

    __getattr__ = dict.__getitem__


def _install_frappe_stub(users: dict[str, dict]) -> types.ModuleType:
    frappe = types.ModuleType("frappe")
    frappe.local = types.SimpleNamespace(response={})
    # SecretSource reads site config; the tests provide the state secret.
    frappe.conf = {"oauth_state_secret": "test-state-secret"}
    frappe.ValidationError = type("ValidationError", (Exception,), {})
    frappe.whitelist = lambda *args, **kwargs: (lambda fn: fn)

    def throw(message, exc=None):
        raise (exc or Exception)(message)

    frappe.throw = throw

    def get_value(doctype, filters, fields=None, as_dict=False):
        user = users.get(filters)
        if not user:
            return None
        return User(user) if as_dict else user.get(fields)

    frappe.db = types.SimpleNamespace(get_value=get_value)

    integrations = types.ModuleType("frappe.integrations")
    oauth2 = types.ModuleType("frappe.integrations.oauth2")

    def core_openid_profile(*args, **kwargs):
        # What Frappe sets today: the address, but no sub/email_verified.
        frappe.local.response.update({"email": "ada@example.com", "name": "Ada"})

    oauth2.openid_profile = core_openid_profile
    frappe.integrations = integrations
    integrations.oauth2 = oauth2
    sys.modules["frappe"] = frappe
    sys.modules["frappe.integrations"] = integrations
    sys.modules["frappe.integrations.oauth2"] = oauth2
    return frappe


class UserInfoClaimsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # One stub for the whole class: oauth.py binds `frappe` at import.
        cls.users: dict[str, dict] = {}
        cls.frappe = _install_frappe_stub(cls.users)
        def get_value(doctype, filters, fields=None, as_dict=False):
            key = filters.get("email") if isinstance(filters, dict) else filters
            return User(cls.users[key]) if key in cls.users and as_dict else None

        cls.frappe.db.get_value = get_value
        import importlib
        from ho_tenant import secrets as ho_secrets

        importlib.reload(ho_secrets)
        from ho_tenant import oauth

        cls.oauth = importlib.reload(oauth)

    def setUp(self):
        # Other test modules install their own frappe stub during discovery.
        # Re-bind ours before every test so oauth.py sees the state secret.
        sys.modules["frappe"] = self.frappe
        self.users.clear()
        self.frappe.local.response = {}

    def run_claims(self, users):
        self.users.update(users)
        self.oauth.openid_profile()
        return self.frappe.local.response

    def user(self, **overrides):
        return {
            "name": "ada@example.com",
            "enabled": 1,
            "user_type": "System User",
            "reset_password_key": None,
            **overrides,
        }

    def test_admin_created_user_gets_stable_sub_and_verified_email(self):
        response = self.run_claims({"ada@example.com": self.user()})
        self.assertEqual(response["sub"], "ada@example.com")
        self.assertIs(response["email_verified"], True)

    def test_self_signed_up_user_with_pending_verification_is_unverified(self):
        response = self.run_claims(
            {"ada@example.com": self.user(user_type="Website User", reset_password_key="abc")}
        )
        self.assertIs(response["email_verified"], False)

    def test_self_signed_up_user_who_completed_verification_is_verified(self):
        response = self.run_claims(
            {"ada@example.com": self.user(user_type="Website User", reset_password_key=None)}
        )
        self.assertIs(response["email_verified"], True)

    def test_disabled_user_is_explicitly_unverified(self):
        response = self.run_claims({"ada@example.com": self.user(enabled=0)})
        self.assertEqual(response["sub"], "ada@example.com")
        self.assertIs(response["email_verified"], False)

    def test_no_claims_without_a_matching_user(self):
        response = self.run_claims({})
        self.assertNotIn("sub", response)
        self.assertNotIn("email_verified", response)

    def test_oauth_state_is_bound_to_its_domain(self):
        state = self.oauth.oauth_state("a.localtest.me", now=1000)
        self.assertTrue(self.oauth.verify_oauth_state(state, "a.localtest.me", now=1001))
        # A flow started on tenant A cannot complete on tenant B.
        self.assertFalse(self.oauth.verify_oauth_state(state, "b.localtest.me", now=1001))

    def test_expired_oauth_state_is_rejected(self):
        state = self.oauth.oauth_state("a.localtest.me", now=1000)
        self.assertFalse(
            self.oauth.verify_oauth_state(state, "a.localtest.me", now=1000 + self.oauth.STATE_TTL_SECONDS + 1)
        )

    def test_tampered_oauth_state_is_rejected(self):
        state = self.oauth.oauth_state("a.localtest.me", now=1000)
        body, signature = state.split(".", 1)
        forged = body[:-2] + ("AA" if body[-2:] != "AA" else "BB")
        self.assertFalse(self.oauth.verify_oauth_state(f"{forged}.{signature}", "a.localtest.me", now=1001))
        self.assertFalse(self.oauth.verify_oauth_state("not-a-state", "a.localtest.me", now=1001))

    def test_oauth_state_fails_closed_without_a_secret(self):
        saved = self.frappe.conf.pop("oauth_state_secret")
        try:
            with self.assertRaises(self.frappe.ValidationError):
                self.oauth.oauth_state("a.localtest.me", now=1000)
        finally:
            self.frappe.conf["oauth_state_secret"] = saved

    def test_raven_redirect_is_off_by_default(self):
        self.assertEqual(
            self.oauth.allowed_redirect_uris(["https://a.localtest.me/cb", "raven.thecommit.company://oauth"]),
            ["https://a.localtest.me/cb"],
        )

    def test_raven_redirect_needs_the_explicit_flag(self):
        self.frappe.conf["allow_raven_redirect"] = 1
        try:
            self.assertEqual(
                self.oauth.allowed_redirect_uris(["raven.thecommit.company://oauth"]),
                ["raven.thecommit.company://oauth"],
            )
        finally:
            self.frappe.conf.pop("allow_raven_redirect", None)

    def test_hook_is_registered_not_core_patched(self):
        hooks = (REPO / "server" / "ho_tenant" / "ho_tenant" / "hooks.py").read_text(encoding="utf-8")
        self.assertIn(
            '"frappe.integrations.oauth2.openid_profile": "ho_tenant.oauth.openid_profile"', hooks
        )


if __name__ == "__main__":
    unittest.main()
