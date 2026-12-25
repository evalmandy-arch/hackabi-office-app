"""suitectl: operator CLI for the Phase 1 control plane."""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from typing import Any


def request(method: str, url: str, body: dict[str, Any] | None = None, token: str | None = None) -> tuple[int, dict[str, Any]]:
    raw = json.dumps(body).encode() if body is not None else None
    headers = {"Accept": "application/json"}
    if raw is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = token
    req = urllib.request.Request(url, data=raw, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode())


def wait_for_job(api: str, job_id: str, token: str | None, timeout: float = 120.0) -> dict[str, Any]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        status, payload = request("GET", f"{api}/api/v1/jobs/{job_id}", token=token)
        job = payload.get("job", {})
        if job.get("status") in ("completed", "failed"):
            return job
        time.sleep(0.3)
    raise TimeoutError(f"job {job_id} did not finish within {timeout}s")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="suitectl")
    parser.add_argument("--api", default="http://127.0.0.1:8788")
    parser.add_argument("--token", default=None)
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("tenant")
    add.add_argument("action", choices=["add", "status", "remove", "deploy", "adopt"])
    add.add_argument("target")
    add.add_argument("--company", default=None)
    add.add_argument("--email", default=None)
    add.add_argument("--site", default=None)
    add.add_argument("--reason", default=None)
    add.add_argument("--wait", action="store_true")

    job = sub.add_parser("job")
    job.add_argument("id")

    args = parser.parse_args(argv)
    api = args.api.rstrip("/")
    if args.command == "job":
        status, payload = request("GET", f"{api}/api/v1/jobs/{args.id}", token=args.token)
    elif args.action == "add":
        status, payload = request("POST", f"{api}/api/v1/tenants", {
            "company_name": args.company or args.target,
            "admin_email": args.email or f"admin@{args.target}",
            "instance": args.target,
        }, token=args.token)
        if status < 300 and args.wait and payload.get("job"):
            payload["job"] = wait_for_job(api, payload["job"]["id"], args.token)
            if payload["job"]["status"] != "completed":
                print(json.dumps(payload, indent=2), file=sys.stderr)
                return 1
    elif args.action == "status":
        status, payload = request("GET", f"{api}/api/v1/tenants/{args.target}", token=args.token)
    elif args.action == "remove":
        status, payload = request("DELETE", f"{api}/api/v1/tenants/{args.target}?confirm=true", token=args.token)
    elif args.action == "adopt":
        status, payload = request("POST", f"{api}/api/v1/tenants/{args.target}/adopt",
                                  {"site_name": args.site or args.target, "reason": args.reason or "tenant-0-adoption"},
                                  token=args.token)
        if status < 300 and args.wait and payload.get("job"):
            payload["job"] = wait_for_job(api, payload["job"]["id"], args.token)
    else:  # deploy
        status, payload = request("POST", f"{api}/api/v1/tenants/{args.target}/deploy", {}, token=args.token)
        if status < 300 and args.wait and payload.get("job"):
            payload["job"] = wait_for_job(api, payload["job"]["id"], args.token)
    print(json.dumps(payload, indent=2))
    return 0 if status < 300 else 1


if __name__ == "__main__":
    raise SystemExit(main())
