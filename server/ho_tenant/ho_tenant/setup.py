"""Provisioning defaults for a tenant site."""

from __future__ import annotations

import frappe


def after_install() -> None:
    """Business tenants start closed: no public self-signup, no guest chat.

    Frappe's public sign-up creates an enabled Website User and emails a
    verification link. A tenant site is provisioned with its accounts by an
    administrator or the suite's SSO, so the public form is off by default.
    An operator can re-enable it in Website Settings for a consumer tenant.
    """
    frappe.db.set_single_value("Website Settings", "disable_signup", 1)
    disable_flow_guest_access()
    disable_oauth_consent()


def disable_oauth_consent() -> int:
    """Provisioning default: approved OAuth clients never show a consent gate.

    The client registration is the approval. Returns how many clients were
    changed from prompting to automatic authorization.
    """
    if not frappe.db.exists("DocType", "OAuth Client"):
        return 0
    names = frappe.get_all("OAuth Client", filters={"skip_authorization": 0}, pluck="name")
    for name in names:
        frappe.db.set_value("OAuth Client", name, "skip_authorization", 1)
    return len(names)


def disable_flow_guest_access() -> int:
    """Provisioning default: no Flow agent is public, so guest chat is off.

    Flow's guest methods (`start`, `send`, `entries`, `can_stream`) are open
    only for an agent marked Public, and a guest chat runs its tools as Guest
    in Auto-approve. A tenant enables that deliberately, agent by agent.
    Returns how many agents were made private.
    """
    if not frappe.db.exists("DocType", "Flow Agent"):
        return 0
    names = frappe.get_all("Flow Agent", filters={"public": 1}, pluck="name")
    for name in names:
        frappe.db.set_value("Flow Agent", name, "public", 0)
    return len(names)


def enforce_flow_guest_access_off() -> None:
    """Post-sync hook: Flow's own syncs may re-create a public agent.

    Registered as ``after_migrate``; the tenant gate also checks the result.
    """
    made_private = disable_flow_guest_access()
    if made_private:
        frappe.logger("ho_tenant").warning("flow: made %s public agent(s) private", made_private)
    approved = disable_oauth_consent()
    if approved:
        frappe.logger("ho_tenant").warning("oauth: made %s client(s) skip consent", approved)
