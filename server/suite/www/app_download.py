import os
from datetime import datetime

import frappe

no_cache = 1

LOCAL_NAME = "HomeOffice-debug.apk"


def get_context(context):
    """Public download page for Android updates (no account needed)."""
    from suite import __version__

    context.version = __version__ or "latest"
    context.app_download_url = f"/files/{LOCAL_NAME}"
    context.title = "Download Home Office for Android"

    path = frappe.get_site_path("public", "files", LOCAL_NAME)
    if os.path.exists(path):
        # A daily job refreshes the file from the android-latest release; its
        # mtime is the release date, so the page says how fresh the build is.
        built = datetime.fromtimestamp(os.path.getmtime(path))
        context.updated = f"updated {built.strftime('%d %B %Y')}"
    else:
        context.updated = "the latest build"
    return context
