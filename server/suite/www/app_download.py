import frappe

no_cache = 1


def get_context(context):
    """Public download page for Android updates (no account needed)."""
    from suite import __version__

    context.version = __version__ or "latest"
    context.updated = "latest build"
    context.app_download_url = (
        "https://github.com/evalmandy-arch/hackabi-suite-app"
        "/releases/download/android-latest/HomeOffice-debug.apk"
    )
    context.title = "Download Home Office for Android"
    return context
