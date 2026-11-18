"""Keep the Android download page pointed at the newest published build.

The APK workflow (`.github/workflows/mobile.yml`, in this repository) attaches
the debug build to the `android-latest` release of `hackabi-office-app`. That
repository is private, so the backend needs a token. Set it once on the site:

    bench --site office.hackabi.com set-config github_token <token>

The daily job then copies the assets to `sites/<site>/public/files/`, which is
what `/app-download` links to. Until it has a token, or if GitHub is unreachable,
an existing file is left alone: the page never breaks because the release
lookup failed.

Two rules keep a working download from being replaced by a worse one:

* the asset must be newer than the file already on disk. The file's mtime is
  what the page prints as the build date, so a stale release (or a repo whose
  `android-latest` tag stopped moving) can never walk the page backwards;
* the body must be big enough to be an APK. A 200 carrying an error page or a
  JSON body would otherwise be written straight over the last good build.
"""

from __future__ import annotations

import os
from datetime import datetime

import frappe
import requests

# The release is published by this repository's own workflow. It used to live in
# `hackabi-suite-app` and this constant was never moved with the code, so the
# daily job fetched a build from before the split.
RELEASE_API = "https://api.github.com/repos/evalmandy-arch/hackabi-office-app/releases/tags/android-latest"
# Two Android builds ship from the same release: the Office build, which stays
# the contract for `/app-download`, and the Desk build, which opens the ERP
# Desk site. Both install side by side — different application ids, same key.
APK_TARGETS = (
    ("HomeOffice-debug.apk", ("HomeOffice-debug.apk", "app-debug.apk")),
    ("HomeOffice-Desk.apk", ("HomeOffice-Desk.apk",)),
)
LOCAL_NAME = "HomeOffice-debug.apk"  # the Office build; kept for existing callers

# Anything smaller is not an APK; the shells build at ~4-8 MB.
MIN_APK_BYTES = 100_000


def _stamp_seconds(payload: dict, asset: dict) -> float | None:
    """When the asset was published, as a unix timestamp (or None)."""
    stamp = asset.get("updated_at") or payload.get("published_at")
    if not stamp:
        return None
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _token() -> str:
    return (frappe.conf.get("github_token") or os.environ.get("GHCR_TOKEN") or "").strip()


def local_path() -> str:
    """Public location of the Office build (module-private callers keep this)."""
    return _path_for("HomeOffice-debug.apk")


def _path_for(name: str) -> str:
    return frappe.get_site_path("public", "files", name)


def _sync_one(release: dict, assets: list, local_name: str, candidates: tuple) -> str | None:
    """Sync one build. Returns the public path when (re)written, else None."""
    asset = next(
        (row for name in candidates for row in assets if row.get("name") == name), None
    )
    if not asset:
        frappe.log_error(f"Android release has no {local_name} asset", "app_release")
        return None

    path = _path_for(local_name)
    published = _stamp_seconds(release, asset)

    # Never walk the download backwards: the file's mtime is the date the page
    # prints, so a release older than what is already served is a no-op. The
    # one-second slack absorbs filesystem timestamp precision.
    if (
        published is not None
        and os.path.exists(path)
        and os.path.getmtime(path) >= published - 1
    ):
        return path

    token = _token()
    try:
        download = requests.get(
            asset["url"],
            headers={
                "Authorization": f"token {token}",
                "Accept": "application/octet-stream",
            },
            timeout=180,
        )
    except requests.RequestException as error:
        frappe.log_error(f"Android APK download failed for {local_name}: {error}", "app_release")
        return None
    if download.status_code != 200 or not download.content:
        frappe.log_error(
            f"Android APK download answered {download.status_code} for {local_name}",
            "app_release",
        )
        return None
    if len(download.content) < MIN_APK_BYTES:
        frappe.log_error(
            f"Android APK download for {local_name} is {len(download.content)} bytes; "
            "refusing to replace the served build",
            "app_release",
        )
        return None

    os.makedirs(os.path.dirname(path), exist_ok=True)
    temporary = f"{path}.part"
    with open(temporary, "wb") as handle:
        handle.write(download.content)
    os.replace(temporary, path)

    # The page shows when the build was published, not when this server
    # happened to fetch it.
    if published is not None:
        os.utime(path, (published, published))
    return path


def sync_apk() -> str | None:
    """Copy the newest released builds into /files. A no-op without a token."""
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

    synced = [
        _sync_one(payload, assets, local_name, candidates)
        for local_name, candidates in APK_TARGETS
    ]
    synced = [path for path in synced if path is not None]
    # Return the Office build for callers that expect one path; the logs and
    # page use their own reads of both files, so the summary is only for the
    # trigger's audit trail.
    return synced[0] if synced else None
