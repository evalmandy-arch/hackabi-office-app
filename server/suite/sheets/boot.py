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
    The sheet's own "Ask AI" entry point. True only when an admin has turned
    the feature on **and** a model can actually answer — a stored provider key,
    or the keyless ``mock``/``demo`` model. This mirrors what the settings
    dialog computes after a save, so the ribbon and the dialog cannot disagree.
    Off by default: the ``Sheets AI Settings`` Single ships disabled.

``ai_assist_can_configure``
    Whether this session may open the org-level AI settings form. Saving is
    already gated server-side to System Manager (``save_ai_settings``); the boot
    flag only decides whether to offer a menu entry that would be refused.
"""

from __future__ import annotations

import frappe

# The Single that holds the org-level provider choice (`suite.sheets.api`).
AI_SETTINGS = "Sheets AI Settings"
# Keyless modes: the heuristic-only answer path, useful on a fresh site.
DEMO_MODES = ("mock", "demo")


def extend_bootinfo(bootinfo) -> None:
    # Default to legacy behaviour — opt-in to the Hocuspocus path per-site.
    bootinfo.collab_v2 = bool(frappe.conf.get("collab_v2") or False)
    # `None` lets the frontend fall back to the same-origin `/collab/` URL.
    bootinfo.collab_ws_url = frappe.conf.get("collab_ws_url") or None

    # Boot info is built for every session, including Guest. A missing Single
    # (a site that has not migrated) or a password field the doctype does not
    # have must not take the site's boot payload down; both answer "off".
    try:
        settings = frappe.get_cached_doc(AI_SETTINGS)
        key = settings.get_password("api_key", raise_exception=False) or ""
        model = str(settings.model or "").strip().lower()
        bootinfo.ai_assist_enabled = bool(settings.enabled) and bool(key or model in DEMO_MODES)
    except Exception:
        bootinfo.ai_assist_enabled = False

    try:
        bootinfo.ai_assist_can_configure = "System Manager" in frappe.get_roles()
    except Exception:
        bootinfo.ai_assist_can_configure = False
