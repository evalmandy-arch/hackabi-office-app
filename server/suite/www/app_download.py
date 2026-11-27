import os
from datetime import datetime

import frappe

no_cache = 1

APK_FILES = (
    # (public file, context key for the date the page prints)
    ("HomeOffice-debug.apk", "updated"),
)

# Keep in step with mobile/android/app/build.gradle so a phone can tell which
# build it has and whether it points at the single site.
OFFICE_VERSION = "1.12 (build 13)"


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
