"""Provisioning defaults for a tenant site."""

from __future__ import annotations

import frappe


def after_install() -> None:
    """Business tenants start closed: no public self-signup.

    Frappe's public sign-up creates an enabled Website User and emails a
    verification link. A tenant site is provisioned with its accounts by an
    administrator or the suite's SSO, so the public form is off by default.
    An operator can re-enable it in Website Settings for a consumer tenant.
    """
    frappe.db.set_single_value("Website Settings", "disable_signup", 1)
