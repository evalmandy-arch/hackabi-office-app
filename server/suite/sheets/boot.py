"""Surface a handful of site_config values to the browser via ``frappe.boot``.

The frontend reads ``window.frappe.boot.collab_v2`` and
``window.frappe.boot.collab_ws_url`` to decide whether to use the
Hocuspocus-backed collab path and where to connect. Both are sourced
from ``site_config.json`` so toggling a single site doesn't require a
frontend rebuild.

Wired in ``suite.suite_core.boot.extend_bootinfo``.

Two more fields are derived rather than configured, because they describe the
site's current state and a stale ``site_config`` copy would be a second truth:

``ai_assist_enabled``
    The sheet's own "Ask AI" entry point. True only when the central Suite AI
    gateway is on and can answer — either its org key is set or this user has
    a personal key. Derived from the same ``status()`` the settings dialog
    reads, so the ribbon and the dialog cannot disagree.

``ai_assist_can_configure``
    Whether this session may open the org-level AI settings form. Saving is
    already gated server-side to System Manager (``save_ai_settings``); the boot
    flag only decides whether to offer a menu entry that would be refused.
"""

from __future__ import annotations

import frappe

def extend_bootinfo(bootinfo) -> None:
    # Default to legacy behaviour — opt-in to the Hocuspocus path per-site.
    bootinfo.collab_v2 = bool(frappe.conf.get("collab_v2") or False)
    # `None` lets the frontend fall back to the same-origin `/collab/` URL.
    bootinfo.collab_ws_url = frappe.conf.get("collab_ws_url") or None

    # Boot info is built for every session, including Guest. The old per-app
    # ``Sheets AI Settings`` Single no longer exists: every editor now shares
    # the central gateway, so read the same status() the settings dialog uses.
    # Any failure answers "off" instead of taking the boot payload down.
    try:
        from suite.suite_core.api.ai import status as ai_status

        state = ai_status()
        bootinfo.ai_assist_enabled = bool(
            state.get("enabled")
            and (state.get("configured") or state.get("byok_set"))
        )
    except Exception:
        bootinfo.ai_assist_enabled = False

    try:
        bootinfo.ai_assist_can_configure = "System Manager" in frappe.get_roles()
    except Exception:
        bootinfo.ai_assist_can_configure = False
