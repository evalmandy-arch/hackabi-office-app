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
        cls.frappe.db.get_value = lambda doctype, filters, fields=None, as_dict=False: (
            User(cls.users[filters]) if filters in cls.users and as_dict else None
        )
        from ho_tenant import oauth

        cls.oauth = oauth

    def setUp(self):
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

    def test_hook_is_registered_not_core_patched(self):
        hooks = (REPO / "server" / "ho_tenant" / "ho_tenant" / "hooks.py").read_text(encoding="utf-8")
        self.assertIn(
            '"frappe.integrations.oauth2.openid_profile": "ho_tenant.oauth.openid_profile"', hooks
        )


if __name__ == "__main__":
    unittest.main()
