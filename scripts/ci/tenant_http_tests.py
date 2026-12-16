#!/usr/bin/env python3
"""HTTP-level checks for ho_tenant.api (T0.3 CI).

Runs against a real bench started by the tenant-verify workflow:
  HO_BASE       http://127.0.0.1:8000
  HO_SITE       the site name (sent as X-Frappe-Site-Name)
  HO_TENANT_ID  the tenant id stored in HO Tenant Settings
  HO_SECRET     the per-tenant agent secret (derived from the site secret)

Checks: a valid apply, a stale version, a bad signature, and ETag -> 304 on
public_config. Exits non-zero on the first failed expectation.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("HO_BASE", "http://127.0.0.1:8000")
SITE = os.environ["HO_SITE"]
TENANT_ID = os.environ["HO_TENANT_ID"]
SECRET = os.environ["HO_SECRET"]


def headers(extra: dict | None = None) -> dict:
    value = {"X-Frappe-Site-Name": SITE, "Content-Type": "application/json"}
    value.update(extra or {})
    return value


def status(url: str, data: bytes | None = None, extra: dict | None = None) -> tuple[int, dict]:
    request = urllib.request.Request(url, data=data, headers=headers(extra))
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, dict(response.headers)
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers)


def get_json(url: str) -> tuple[int, dict]:
    request = urllib.request.Request(url, headers=headers())
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        return error.code, {}


def post_apply(payload: dict, signature: str | None = None) -> int:
    body = json.dumps(payload).encode()
    if signature is None:
        signature = hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    code, _ = status(f"{BASE}/api/method/ho_tenant.api.apply_config", body, {"X-HO-Signature": signature})
    return code


def main() -> int:
    base = {"tenant_id": TENANT_ID, "timestamp": int(time.time())}
    checks: list[tuple[str, bool]] = []

    # Fresh site, before any apply: no entitlement list means every app is
    # enabled (the safe default; an empty list must never lock users out).
    fresh_code, fresh_body = get_json(f"{BASE}/api/method/ho_tenant.api.public_config")
    fresh_apps = (fresh_body.get("message") or {}).get("enabled_apps")
    checks.append(("fresh site enables every app by default", fresh_code == 200 and not fresh_apps))

    # A flood of rejected attempts must never throttle the next valid request.
    flood_codes = [post_apply({**base, "config_version": 999}, signature="00" * 32) for _ in range(20)]
    checks.append(("20 bad requests all rejected", all(code >= 400 for code in flood_codes)))

    valid = post_apply({
        **base,
        "config_version": 2,
        "enabled_apps": ["drive", "sheets"],
        "branding": {"primary": "#123456", "product_name": "Tenant Verify"},
        "app_urls": {"booking": "https://booking.localtest.me/auth/oauth"},
    })
    checks.append(("valid apply after 20 bad requests (200)", valid == 200))

    stale = post_apply({**base, "config_version": 1})
    checks.append(("stale version rejected (>=400)", stale >= 400))

    bad_sig = post_apply({**base, "config_version": 3}, signature="00" * 32)
    checks.append(("bad signature rejected (>=400)", bad_sig >= 400))

    old_ts = post_apply({**base, "timestamp": int(time.time()) - 3600, "config_version": 4})
    checks.append(("old timestamp rejected (>=400)", old_ts >= 400))

    wrong_tenant = post_apply({**base, "tenant_id": "t_other0000000", "config_version": 5})
    checks.append(("wrong tenant_id rejected (>=400)", wrong_tenant >= 400))

    invalid_brand = post_apply({
        **base, "config_version": 6,
        "branding": {"primary": "javascript:alert(1)"},
        "app_urls": {"drive": "https://backend:8000"},
    })
    checks.append(("invalid branding/app_url rejected (>=400)", invalid_brand >= 400))

    # After every rejection above, one more valid request must still succeed.
    still_valid = post_apply({**base, "config_version": 7, "enabled_apps": ["drive"]})
    checks.append(("valid apply after all rejections (200)", still_valid == 200))

    code, response_headers = status(f"{BASE}/api/method/ho_tenant.api.public_config")
    # HTTP header names are case-insensitive; urllib keeps the case the server sent.
    folded = {key.lower(): value for key, value in response_headers.items()}
    etag = folded.get("etag", "")
    checks.append(("public_config 200 with ETag", code == 200 and bool(etag)))
    if code != 200 or not etag:
        print(f"  public_config diagnostics: status={code} headers={dict(response_headers)}")
    not_modified, _ = status(
        f"{BASE}/api/method/ho_tenant.api.public_config", extra={"If-None-Match": etag or ""}
    )
    checks.append(("If-None-Match -> 304", not_modified == 304))

    failed = 0
    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
        failed += 0 if ok else 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
