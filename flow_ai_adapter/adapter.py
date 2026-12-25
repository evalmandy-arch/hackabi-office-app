"""Option B: OpenAI-compatible face on the full Flow engine.

Each editor AI call opens or reuses a Flow session for (tenant, user, agent) and
calls /sessions/{sid}/run, translating Flow's SSE events into OpenAI
`chat.completion.chunk` streams or a single `chat.completion`. The editors,
Suite AI Settings and Suite AI Log stay untouched; Flow owns the model, agent
instructions, 25 tools, approval gates, memory, knowledge and usage.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .flow_client import FlowClient, FlowError, parse_sse
from .openai_compat import sse_to_chunks, sse_to_completion

EXACT_MODEL = os.environ.get("HO_FLOW_MODEL", "GLM-4.7-Flash")


class FlowAIAdapter:
    def __init__(self, client: FlowClient, *, token: str, agent_id: str = "",
                 model: str = EXACT_MODEL, mcp_enabled: bool = True) -> None:
        self.client = client
        self.token = token
        self.agent_id = agent_id
        self.model = model
        self.mcp_enabled = mcp_enabled
        self._sessions: dict[tuple[str, str, str, str], str] = {}
        self._lock = threading.Lock()

    def session(self, tenant_id: str, user: str, doc: str) -> str:
        """One Flow session per user per document (never shared across documents)."""
        key = (tenant_id, user, doc, self.agent_id)
        with self._lock:
            if key not in self._sessions:
                self._sessions[key] = self.client.create_session(
                    agent_id=self.agent_id, tenant_id=tenant_id, user=user, doc=doc)
            return self._sessions[key]

    def complete(self, body: dict[str, Any], *, method: str = "POST") -> dict[str, Any]:
        requested = body.get("model") or self.model
        # Exact casing matters: lowercase "glm-4.7-flash" silently stops emitting
        # tool_calls in the pinned Flow model layer.
        if requested.lower() == self.model.lower() and requested != self.model:
            raise ValueError(f"model must be spelled exactly {self.model!r} (lowercase loses tool_calls)")
        if body.get("auto_approve"):
            raise PermissionError("auto-approval is forbidden; approvals require an explicit end-user decision")
        tenant = str(body.get("tenant_id") or body.get("x-tenant-id") or "default")
        user = str(body.get("user") or "Guest")
        if user in ("", "Guest", "Administrator"):
            raise PermissionError("adapter must run as the end user, not Guest or Administrator")
        doc = str(body.get("doc") or body.get("document") or "default")
        sid = self.session(tenant, user, doc)
        sse = self.client.run_session(
            sid,
            messages=body.get("messages") or [],
            tools=body.get("tools"),
            model=requested,
            user=user,
            doc=doc,
        )
        events = list(parse_sse(sse))
        if body.get("stream"):
            return {"stream": list(sse_to_chunks(events, model=requested))}
        return sse_to_completion(events, model=requested)

    def models(self) -> dict[str, Any]:
        upstream = self.client.models()
        models = upstream or [{"id": self.model, "object": "model", "owned_by": "flow"}]
        return {"object": "list", "data": models}

    def tools(self) -> dict[str, Any]:
        if not self.mcp_enabled:
            return {"tools": []}
        return {"tools": self.client.tools()}


def make_handler(adapter: FlowAIAdapter) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args: Any) -> None:
            return

        def _authorized(self) -> bool:
            return self.headers.get("Authorization") == "Bearer " + adapter.token

        def _send(self, status: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_stream(self, chunks: list[dict[str, Any]]) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            for chunk in chunks:
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/health":
                return self._send(200, {"ok": True, "service": "ho-flow-ai-adapter", "model": adapter.model})
            if not self._authorized():
                return self._send(401, {"error": {"message": "unauthorized", "type": "authentication_error"}})
            if self.path == "/v1/models":
                return self._send(200, adapter.models())
            if self.path == "/mcp-rest/tools/list":
                return self._send(200, adapter.tools())
            return self._send(404, {"error": {"message": "not_found"}})

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/v1/chat/completions":
                return self._send(404, {"error": {"message": "not_found"}})
            if not self._authorized():
                return self._send(401, {"error": {"message": "unauthorized", "type": "authentication_error"}})
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
                result = adapter.complete(body)
            except ValueError as exc:
                return self._send(422, {"error": {"message": str(exc), "type": "invalid_request_error"}})
            except PermissionError as exc:
                return self._send(403, {"error": {"message": str(exc), "type": "permission_error"}})
            except FlowError as exc:
                return self._send(exc.status, {"error": {"message": exc.message, "type": "flow_error"}})
            if body.get("stream"):
                return self._send_stream(result["stream"])
            return self._send(200, result)

    return Handler


def serve(adapter: FlowAIAdapter, host: str = "127.0.0.1", port: int = 4010) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(adapter))


def from_env() -> FlowAIAdapter:
    # Track C: point at the Home Office site's OWN Flow daemon (office.internal),
    # not the host-bench site1.local, and use the dedicated read-only agent.
    return FlowAIAdapter(
        FlowClient(os.environ["FLOW_DAEMON_URL"], os.environ.get("FLOW_DAEMON_SECRET", "")),
        token=os.environ.get("HO_FLOW_ADAPTER_TOKEN", ""),
        agent_id=os.environ.get("HO_FLOW_AGENT_ID", "Editor Assistant"),
        model=EXACT_MODEL,
        mcp_enabled=os.environ.get("HO_FLOW_MCP_ENABLED", "1") != "0",
    )


if __name__ == "__main__":  # pragma: no cover
    import argparse

    parser = argparse.ArgumentParser(description="Flow Option B OpenAI-compatible adapter")
    parser.add_argument("--port", type=int, default=4010)
    args = parser.parse_args()
    srv = serve(from_env(), "0.0.0.0", args.port)
    print(f"ho-flow-ai-adapter listening on {args.port}, model={EXACT_MODEL}", flush=True)
    srv.serve_forever()
