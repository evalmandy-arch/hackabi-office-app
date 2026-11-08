"""Keep the Android download page pointed at the newest published build.

The APK workflow attaches the debug build to the `android-latest` GitHub
release. The repository is private, so the backend needs a token. Set it once
on the site:

    bench --site desk.hackabi.com set-config github_token <token>

The daily job then copies the asset to `sites/<site>/public/files/HomeOffice-debug.apk`,
which is what `/app-download` links to. Until it has a token, or if GitHub is
unreachable, an existing file is left alone: the page never breaks because the
release lookup failed.
"""

from __future__ import annotations

import os
from datetime import datetime

import frappe
import requests

RELEASE_API = "https://api.github.com/repos/evalmandy-arch/hackabi-suite-app/releases/tags/android-latest"
ASSET_NAMES = ("HomeOffice-debug.apk", "app-debug.apk")
LOCAL_NAME = "HomeOffice-debug.apk"


def local_path() -> str:
    return frappe.get_site_path("public", "files", LOCAL_NAME)


def _token() -> str:
    return (frappe.conf.get("github_token") or os.environ.get("GHCR_TOKEN") or "").strip()


def sync_apk() -> str | None:
    """Copy the newest released APK into /files. A no-op without a token."""
    token = _token()
    if not token:
        return None

    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github+json",
    }
    try:
        release = requests.get(RELEASE_API, headers=headers, timeout=30)
    except requests.RequestException as error:
        frappe.log_error(f"Android release lookup failed: {error}", "app_release")
        return None
    if release.status_code != 200:
        frappe.log_error(
            f"Android release lookup answered {release.status_code}", "app_release"
        )
        return None

    payload = release.json()
    assets = payload.get("assets") or []
    asset = next(
        (row for name in ASSET_NAMES for row in assets if row.get("name") == name), None
    )
    if not asset:
        frappe.log_error("Android release has no APK asset", "app_release")
        return None

    try:
        download = requests.get(
            asset["url"],
            headers={**headers, "Accept": "application/octet-stream"},
            timeout=180,
        )
    except requests.RequestException as error:
        frappe.log_error(f"Android APK download failed: {error}", "app_release")
        return None
    if download.status_code != 200 or not download.content:
        frappe.log_error(
            f"Android APK download answered {download.status_code}", "app_release"
        )
        return None

    path = local_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temporary = f"{path}.part"
    with open(temporary, "wb") as handle:
        handle.write(download.content)
    os.replace(temporary, path)

    # The page shows when the build was published, not when this server
    # happened to fetch it.
    stamp = asset.get("updated_at") or payload.get("published_at")
    if stamp:
        try:
            moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            seconds = moment.timestamp()
            os.utime(path, (seconds, seconds))
        except ValueError:
            pass
    return path
