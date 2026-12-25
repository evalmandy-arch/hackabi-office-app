"""Cell agent HTTP service: signed JSON API over HTTPS (or HTTP for local tests).

The agent is the only component allowed to touch a cell. Every operation goes
through the signed envelope and the allowlist; successful results are cached
for 24 h in SQLite by idempotency_key. The per-cell signing secret is resolved
from a SecretStore ref (Vault/OpenBao in production) and is never logged.
"""
from __future__ import annotations

import json
import ssl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .fake import FakeCellAgent
from .persistence import IdempotencyCache
from .protocol import Envelope, verify_request
from .secrets import SecretStore, parse_ref


class CellAgent:
    def __init__(self, secret: str | None = None, backend: FakeCellAgent | None = None,
                 *, secret_store: SecretStore | None = None, secret_ref: str | None = None,
                 cache_path: str = ":memory:") -> None:
        if secret is None:
            if secret_store is None or not secret_ref:
                raise ValueError("provide secret or secret_store + secret_ref")
            _, path, version = parse_ref(secret_ref)
            secret = secret_store.get(secret_ref)
            if not secret:
                raise RuntimeError(f"empty cell secret at {path}#{version}")
        self.secret = secret
        self.backend = backend or FakeCellAgent()
        self.cache = IdempotencyCache(cache_path)

    def handle(self, raw_body: bytes, signature: str | None, timestamp: str | None) -> tuple[int, dict[str, Any]]:
        try:
            payload = verify_request(self.secret, raw_body, signature, timestamp)
        except Exception as exc:  # noqa: BLE001 - serialized into stable error taxonomy
            code = getattr(exc, "code", "unauthorized")
            status = getattr(exc, "status", 401)
            return status, {"request_id": None, "ok": False, "result": None,
                            "error": {"code": code, "message": str(exc)}}
        key = payload["idempotency_key"]
        cached = self.cache.get(key)
        if cached:
            return cached
        env = Envelope(
            request_id=payload["request_id"],
            tenant_id=payload["tenant_id"],
            operation=payload["operation"],
            params=payload.get("params") or {},
            issued_at=int(payload["issued_at"]),
            idempotency_key=key,
        )
        response = self.backend.call(env)
        if response["ok"]:
            status = 200
            self.cache.put(key, status, response)
        else:
            status = 502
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


def serve(agent: CellAgent, host: str = "127.0.0.1", port: int = 8787,
          *, certfile: str | None = None, keyfile: str | None = None) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer((host, port), make_handler(agent))
    if certfile and keyfile:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(certfile=certfile, keyfile=keyfile)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    return srv
