"""v1 Registry API (T1.6) with stable error taxonomy."""
from __future__ import annotations

import json
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

from .registry import APIError, Registry

Runner = Callable[[dict[str, Any], dict[str, Any], Registry], list[dict[str, Any]]]


class ControlAPI:
    def __init__(self, registry: Registry, runner: Runner | None = None, token: str | None = None,
                 quotas: Any = None) -> None:
        self.registry = registry
        self.runner = runner
        self.token = token
        self.quotas = quotas

    def handle(self, method: str, path: str, body: dict[str, Any] | None = None,
               *, auth_token: str | None = None) -> tuple[int, dict[str, Any]]:
        body = body or {}
        try:
            if self.token and auth_token != self.token:
                raise APIError("unauthorized", "missing or invalid token")
            parsed = urlparse(path)
            parts = [p for p in parsed.path.split("/") if p]
            query = parse_qs(parsed.query)
            if parts[:2] != ["api", "v1"]:
                raise APIError("not_found", "unknown API version")
            route = parts[2:]
            return self._route(method.upper(), route, body, query)
        except APIError as exc:
            return exc.status, exc.to_dict()

    def _run(self, job: dict[str, Any], tenant: dict[str, Any], params: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        import inspect
        try:
            if self.runner is None:
                raise APIError("agent_unavailable", "no provisioning runner configured")
            sig = inspect.signature(self.runner)
            rows = self.runner(job, tenant, self.registry, params) if len(sig.parameters) >= 4 \
                else self.runner(job, tenant, self.registry)
            result = self.registry.finish_job(job["id"], "completed", "all steps completed")
            return 201, {"tenant": self.registry.get_tenant(tenant["id"]), "job": result, "steps": rows}
        except Exception as exc:  # noqa: BLE001 - mapped into the stable error taxonomy
            code = getattr(exc, "code", None)
            if code not in ("agent_unavailable", "agent_error", "validation_error"):
                code = "job_failed"
            status = 503 if code == "agent_unavailable" else 502 if code == "agent_error" else 409
            result = self.registry.finish_job(job["id"], "failed", str(exc))
            return status, {"error": {"code": code, "message": str(exc), "details": {}}, "job": result}

    def _route(self, method: str, parts: list[str], body: dict[str, Any],
               query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
        reg = self.registry
        if parts == ["tenants"] and method == "POST":
            tenant = reg.create_tenant(
                company_name=body.get("company_name", ""),
                admin_email=body.get("admin_email", ""),
                plan=body.get("plan", "launch"),
                cell=body.get("cell", "cell-0"),
            )
            instance = body.get("instance") or f"t-{tenant['tenant_id'][2:]}.suite.internal"
            domain = reg.add_domain(tenant["id"], instance)
            reg.set_primary_domain(tenant["id"], domain["hostname"])
            job = reg.create_job(tenant["id"], "provision")
            params = {**body, "instance": instance, "domains": [d["hostname"] for d in reg.get_tenant(tenant["id"])["domains"]]}
            return self._run(job, tenant, params)

        if len(parts) >= 2 and parts[0] == "tenants":
            ident = parts[1]
            tenant = reg.get_tenant(ident)
            rest = parts[2:]
            if not rest:
                if method == "GET":
                    return 200, {"tenant": tenant}
                if method == "DELETE":
                    confirm = query.get("confirm", [""])[0].lower() == "true" or body.get("confirm") is True
                    reg.delete_tenant(tenant["id"], confirm=confirm)
                    return 200, {"deleted": tenant["id"]}
            elif rest == ["domains"] and method == "POST":
                return 201, {"domain": reg.add_domain(tenant["id"], body.get("hostname", ""))}
            elif len(rest) == 3 and rest[0] == "domains" and rest[2] == "dns-records" and method == "GET":
                return 200, reg.dns_records(tenant["id"], rest[1])
            elif len(rest) == 3 and rest[0] == "domains" and rest[2] == "verify" and method == "POST":
                return 200, {"domain": reg.verify_domain(tenant["id"], rest[1], verified=body.get("ok", True))}
            elif len(rest) == 3 and rest[0] == "domains" and rest[2] == "primary" and method == "POST":
                return 200, {"domain": reg.set_primary_domain(tenant["id"], rest[1])}
            elif len(rest) == 2 and rest[0] == "domains" and method == "DELETE":
                reg.delete_domain(tenant["id"], rest[1])
                return 200, {"deleted": rest[1]}
            elif rest == ["adopt"] and method == "POST":
                # Tenant #0 adoption: read-only checks first, then adopt the seeded site.
                site = body.get("site_name", "")
                if self.quotas:
                    self.quotas.check(tenant["id"], "users", int(body.get("users", 0)))
                if self.runner is None:
                    raise APIError("agent_unavailable", "no adoption runner configured")
                job = reg.create_job(tenant["id"], "adopt")
                return self._run(job, tenant, {**body, "site_name": site, "reason": body.get("reason", "tenant-0-adoption"),
                                               "instance": body.get("instance") or site})
            elif len(rest) == 1 and rest[0] in ("suspend", "resume", "deploy") and method == "POST":
                action = rest[0]
                if action == "suspend":
                    return 200, {"tenant": reg.set_tenant_status(tenant["id"], "suspended")}
                if action == "resume":
                    return 200, {"tenant": reg.set_tenant_status(tenant["id"], "active")}
                job = reg.create_job(tenant["id"], "deploy")
                domains = [d["hostname"] for d in tenant["domains"]]
                return self._run(job, tenant, {"instance": domains[0] if domains else tenant["tenant_id"],
                                               "domains": domains,
                                               "admin_email": tenant["admin_email"]})
            raise APIError("not_found", f"no route {method} /{ '/'.join(parts) }")

        if len(parts) == 2 and parts[0] == "jobs" and method == "GET":
            return 200, {"job": reg.get_job(parts[1])}
        raise APIError("not_found", f"no route {method} /{ '/'.join(parts) }")


def serve(api: ControlAPI, host: str = "127.0.0.1", port: int = 8788):  # pragma: no cover
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args: Any) -> None:
            return

        def _dispatch(self, method: str) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            try:
                body = json.loads(raw) if raw else {}
            except ValueError:
                body = {}
            status, payload = api.handle(method, self.path, body, auth_token=self.headers.get("Authorization"))
            data = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            self._dispatch("GET")

        def do_POST(self) -> None:  # noqa: N802
            self._dispatch("POST")

        def do_DELETE(self) -> None:  # noqa: N802
            self._dispatch("DELETE")

    return ThreadingHTTPServer((host, port), Handler)
