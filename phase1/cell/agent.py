"""Cell agent HTTP service: signed JSON API over HTTPS (or HTTP for local tests).

The agent is the only component allowed to touch a cell. Every operation goes
through the signed envelope and the allowlist; results are cached by
idempotency_key for 24 h.
"""
from __future__ import annotations

import json
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .fake import FakeCellAgent
from .protocol import Envelope, verify_request

CACHE_TTL = 24 * 3600
# Rollback/cleanup operations always execute and invalidate cached mutations
# for the object they removed, so a rolled-back job can be retried.
CLEANUP_OPS = {
    "site.drop": "site_name",
    "routing.remove": "hostname",
    "relay.stop": "tenant_id",
}


class CellAgent:
    def __init__(self, secret: str, backend: FakeCellAgent | None = None) -> None:
        self.secret = secret
        self.backend = backend or FakeCellAgent()
        self.cache: dict[str, tuple[float, dict[str, Any], dict[str, Any]]] = {}

    def handle(self, raw_body: bytes, signature: str | None, timestamp: str | None) -> tuple[int, dict[str, Any]]:
        try:
            payload = verify_request(self.secret, raw_body, signature, timestamp)
        except Exception as exc:  # noqa: BLE001 - serialized into stable error taxonomy
            code = getattr(exc, "code", "unauthorized")
            status = getattr(exc, "status", 401)
            return status, {"request_id": None, "ok": False, "result": None,
                            "error": {"code": code, "message": str(exc)}}
        key = payload["idempotency_key"]
        op = payload["operation"]
        cached = self.cache.get(key)
        if op not in CLEANUP_OPS and cached and time.time() - cached[0] < CACHE_TTL:
            return 200, cached[1]
        env = Envelope(
            request_id=payload["request_id"],
            tenant_id=payload["tenant_id"],
            operation=payload["operation"],
            params=payload.get("params") or {},
            issued_at=int(payload["issued_at"]),
            idempotency_key=key,
        )
        response = self.backend.call(env)
        if response["ok"] and op not in CLEANUP_OPS:
            self.cache[key] = (time.time(), response, payload)
        if response["ok"] and op in CLEANUP_OPS:
            field = CLEANUP_OPS[op]
            victim = (payload.get("params") or {}).get(field)
            stale = [k for k, (_ts, _resp, cached_payload) in self.cache.items()
                     if (cached_payload.get("params") or {}).get(field) == victim]
            for stale_key in stale:
                self.cache.pop(stale_key, None)
        status = 200 if response["ok"] else 502
        return status, response


def make_handler(agent: CellAgent) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args: Any) -> None:
            return

        def do_GET(self) -> None:  # noqa: N802
            if self.path != "/health":
                self._send(404, {"ok": False, "error": {"code": "not_found", "message": "no such route"}})
                return
            self._send(200, {"ok": True, "service": "ho-cell-agent"})

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/operation":
                self._send(404, {"ok": False, "error": {"code": "not_found", "message": "no such route"}})
                return
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length)
            status, response = agent.handle(
                body,
                self.headers.get("X-HO-Signature"),
                self.headers.get("X-HO-Timestamp"),
            )
            self._send(status, response)

        def _send(self, status: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    return Handler


def serve(agent: CellAgent, host: str = "127.0.0.1", port: int = 8787) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(agent))
