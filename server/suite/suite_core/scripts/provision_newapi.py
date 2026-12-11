"""One-shot provisioning of New API for the Suite.

Run on the app server with the site bench environment:
  cd /home/frappe/frappe-bench/sites && ../env/bin/python <this file>

Reads secrets from /home/ubuntu/ai/.env.ai and writes only the issued gateway
token back to it. Never prints a secret.
"""
import json
import os
from pathlib import Path
from urllib import request, error

ENV = Path("/home/ubuntu/ai/.env.ai")
BASE = "http://127.0.0.1:4140"
REDIRECT = os.environ.get("HO_OIDC_REDIRECT") or f"{frappe.utils.get_url()}/ai/oauth/oidc"


def env_values():
    values = {}
    for line in ENV.read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            values[k.strip()] = v.strip()
    return values


def api(method, path, payload=None, token=None):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with request.urlopen(req, timeout=30) as response:
            return json.loads(response.read().decode() or "{}")
    except error.HTTPError as exc:
        body = exc.read().decode()
        raise RuntimeError(f"{method} {path}: {exc.code} {body[:200]}") from exc


def frappe_oauth_client():
    return json.loads(Path("/tmp/newapi-oauth.json").read_text(encoding="utf-8"))


def main():
    values = env_values()
    oauth = frappe_oauth_client()

    registered = api("POST", "/api/user/register", {
        "username": values["NEWAPI_ROOT_USERNAME"],
        "password": values["NEWAPI_ROOT_PASSWORD"],
        "email": f"admin@{frappe.local.site}",
    })
    if not registered.get("success") and "exist" not in str(registered).lower():
        raise RuntimeError("root registration: " + str(registered)[:200])

    login = api("POST", "/api/user/login", {
        "username": values["NEWAPI_ROOT_USERNAME"],
        "password": values["NEWAPI_ROOT_PASSWORD"],
    })
    token = (login.get("data") or {}).get("access_token")
    if not token:
        raise RuntimeError("root login: " + str(login)[:200])

    channels = api("GET", "/api/channel/search?keyword=Gemini", token=token)
    if not ((channels.get("data") or {}).get("items") or []):
        api("POST", "/api/channel/", {
            "mode": "single",
            "channel": {
                "name": "Gemini",
                "type": 24,
                "key": values["GEMINI_API_KEY"],
                "base_url": "https://generativelanguage.googleapis.com",
                "models": "gemini-3.5-flash,gemini-3.6-flash,gemini-flash-latest,gemini-2.5-flash-lite",
                "group": "default",
                "status": 1,
            },
        }, token=token)

    existing = api("GET", "/api/token/search?keyword=Suite%20Gateway", token=token)
    if not ((existing.get("data") or {}).get("items") or []):
        api("POST", "/api/token/", {
        "name": "Suite Gateway",
        "remain_quota": 1000000,
        "unlimited_quota": True,
        "expired_time": -1,
        "allow_user_quota_query": True,
    }, token=token)
    found = api("GET", "/api/token/search?keyword=Suite%20Gateway", token=token)
    items = (found.get("data") or {}).get("items") or []
    if not items:
        raise RuntimeError("gateway token not found")
    key_result = api("POST", f"/api/token/{items[0]['id']}/key", token=token)
    gateway_key = (key_result.get("data") or {}).get("key")
    if not gateway_key:
        raise RuntimeError("gateway key not returned")

    options = {
        # New API builds the OIDC redirect URI from ServerAddress; it must be
        # the public /ai/ base so the callback reaches the console's own route.
        "ServerAddress": f"{frappe.utils.get_url()}/ai",
        "oidc.display_name": "Desk SSO",
        "oidc.client_id": oauth["client_id"],
        "oidc.client_secret": oauth["client_secret"],
        "oidc.well_known": "",
        "oidc.authorization_endpoint": f"{frappe.utils.get_url()}/api/method/frappe.integrations.oauth2.authorize",
        "oidc.token_endpoint": f"{frappe.utils.get_url()}/api/method/frappe.integrations.oauth2.get_token",
        "oidc.user_info_endpoint": f"{frappe.utils.get_url()}/api/method/frappe.integrations.oauth2.openid_profile",
        "PasswordLoginEnabled": False,
        # OIDC sign-in creates New API users on first login, so general
        # registration must stay on. Password sign-up/login remain disabled.
        "RegisterEnabled": True,
        "PasswordRegisterEnabled": False,
        "SelfUseModeEnabled": "true",
        "oidc.enabled": True,
    }
    for key, value in options.items():
        api("PUT", "/api/option/", {"key": key, "value": value}, token=token)

    lines = [l for l in ENV.read_text().splitlines() if not l.startswith("SUITE_AI_GATEWAY_KEY=")]
    lines.append("SUITE_AI_GATEWAY_KEY=" + gateway_key)
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(ENV, 0o600)
    print("provisioned")


if __name__ == "__main__":
    main()
