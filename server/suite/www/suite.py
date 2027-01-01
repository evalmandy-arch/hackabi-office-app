import os

import frappe

from suite import __version__
from suite.api.account import get_onboarding_state, get_workspace
from suite.suite_core.tenant_context import runtime_config_json

no_cache = 1


def get_context(context):
    """Boot context for the unified Suite SPA.

    Serves every former-app prefix (/suite, /drive, /slides, /sheets, /writer,
    /mail, /meet, /calendar) via website_route_rules -> this page. The Vite-built
    bundle is loaded by www/suite.html (regenerated on `bench build`); Vue Router
    dispatches to the right module client-side.
    """
    csrf_token = frappe.sessions.get_csrf_token()
    frappe.db.commit()

    # the slides service worker must not keep this shell as the offline app
    if frappe.session.user == "Guest":
        frappe.local.response_headers["X-Suite-Guest"] = "1"

    context.boot = get_boot()
    context.boot.csrf_token = csrf_token
    context.ho_runtime = context.boot.ho_runtime
    context.csrf_token = csrf_token
    context.desk_theme = get_desk_theme()
    context.title = "Home Office"
    context.update(_flow_launcher_context())
    return context


def _flow_launcher_context() -> dict:
    """Flow's own launcher UI on Suite pages where Frappe does not add it.

    Frappe's ``flow.launcher.add_to_page`` injects Flow's launcher on the
    app roots it knows (``/suite`` is one), so skip those to avoid loading two
    launchers. Editor routes such as ``/writer``, ``/sheets``, ``/slides`` and
    ``/pdf`` share this Suite shell but are not in that root set, so the shell
    injects the same official launcher there. Failure never breaks the shell.
    """
    if frappe.session.user == "Guest":
        return {}
    try:
        from frappe.flow.api.setup import can_connect
        from frappe.flow.launcher import ISLAND, get_app_roots
        from frappe.flow.lib.model import is_enabled
        from frappe.utils import get_assets_json
        from frappe.utils.jinja_globals import bundled_asset

        path = (getattr(getattr(frappe.local, "request", None), "path", "") or "").strip("/")
        if path.split("/")[0] in get_app_roots():
            return {}
        if not frappe.has_permission("Flow Session", "read") or not (is_enabled() or can_connect()):
            return {}
        assets = get_assets_json()
        return {
            "flow_launcher_js": bundled_asset("flow_launcher.bundle.js"),
            "flow_island_js": assets.get(f"{ISLAND}.island.js", ""),
            "flow_island_css": assets.get(f"{ISLAND}.island.css", ""),
        }
    except Exception:  # noqa: BLE001 - optional UI, never fail the shell
        frappe.log_error(title="Could not resolve the Flow launcher for the Suite shell")
        return {}


def get_desk_theme():
    if frappe.session.user == "Guest":
        return "Light"
    return frappe.get_cached_value("User", frappe.session.user, "desk_theme") or "Light"


def _desk_access():
    """App access for the signed-in account, for the shell.

    Never allowed to break the boot: a site whose admin table is mid-migration
    should still sign its people in, with every app open.
    """
    if frappe.session.user == "Guest":
        return {"suite_is_desk_admin": False, "suite_disabled_apps": []}
    try:
        from suite.suite_core.desk_admin import disabled_apps, is_desk_admin

        return {
            "suite_is_desk_admin": bool(is_desk_admin()),
            "suite_disabled_apps": disabled_apps(),
        }
    except Exception:
        frappe.log_error(title="Could not read desk app access for the boot payload")
        return {"suite_is_desk_admin": False, "suite_disabled_apps": []}


def get_boot():
    sentry_dsn = None
    if frappe.get_system_settings("enable_telemetry"):
        sentry_dsn = os.getenv("SUITE_FRONTEND_SENTRY_DSN")

    # Guests get neutral values: the SPA redirects them to login, so the
    # router never needs the real onboarding state or workspace branding.
    if frappe.session.user == "Guest":
        onboarding_state = {"is_onboarded": False, "can_onboard": False}
        workspace = {"workspace_name": "", "workspace_logo": ""}
    else:
        onboarding_state = get_onboarding_state()
        workspace = get_workspace()

    return frappe._dict(
        {
            "site_name": frappe.local.site,
            "socketio_port": frappe.conf.get("socketio_port") or 9000,
            # Tenant domains/app endpoints for the SPA. No host is baked into
            # the artifact; the shell injects this as window.__HO_RUNTIME__.
            "ho_runtime": runtime_config_json(),
            "sentry_dsn": sentry_dsn,
            "sentry_environment": "development" if frappe.conf.developer_mode else "production",
            "sentry_release": f"suite@{__version__}",
            # Surfaced on window.push_relay_server_url for mail's FCM push setup
            # (frappe-push-notification.ts / PWASettings.vue). Mirrors the old
            # standalone www/mail.py boot, which the suite shell replaced.
            "push_relay_server_url": frappe.conf.get("push_relay_server_url") or "",
            # Onboarding gate, read synchronously by the router (extend_bootinfo
            # does not reach this shell, so the flags live in its own boot).
            "suite_is_onboarded": onboarding_state["is_onboarded"],
            "suite_can_onboard": onboarding_state["can_onboard"],
            # Workspace branding for the launcher navbar.
            "suite_workspace_name": workspace["workspace_name"],
            "suite_workspace_logo": workspace["workspace_logo"],
            # Per-account app access (Admin app). Read synchronously by the
            # router so a disabled app is never mounted, and by the launcher
            # so it is not offered.
            **_desk_access(),
            # `bench set-config disable_slides_service_worker 1` unregisters the worker
            # on every slides visit, no deploy needed
            "disable_slides_service_worker": bool(frappe.conf.get("disable_slides_service_worker")),
        }
    )
