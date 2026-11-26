import os
from datetime import datetime

import frappe

no_cache = 1

APK_FILES = (
    # (public file, context key for the date the page prints)
    ("HomeOffice-debug.apk", "updated"),
    ("HomeOffice-Desk.apk", "desk_updated"),
)

# Keep in step with the office flavor in mobile/android/app/build.gradle so a
# phone can tell an updated build from the one that lacked Meet's native tools.
OFFICE_VERSION = "1.7 (build 8)"


def _stamp(path: str) -> str:
    if not os.path.exists(path):
        return "the latest build"
    built = datetime.fromtimestamp(os.path.getmtime(path))
    return f"updated {built.strftime('%d %B %Y')}"


def get_context(context):
    """Public download page for Android builds (no account needed)."""
    from suite import __version__

    context.version = __version__ or "latest"
    context.office_version = OFFICE_VERSION
    context.title = "Download Home Office for Android"

    for name, key in APK_FILES:
        path = frappe.get_site_path("public", "files", name)
        context[key] = _stamp(path)

    return context
