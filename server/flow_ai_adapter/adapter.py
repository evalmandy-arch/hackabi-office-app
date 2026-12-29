"""Option B: OpenAI-compatible face on the full Flow engine.

Each editor AI call opens or reuses a Flow harness session for (site, user,
document) and runs it on the site's own Flow daemon. The daemon owns the model,
the read-only Editor Assistant prompt, Flow's tools, usage and approval gates;
Suite keeps permissions, settings, budget and audit in its gateway.
"""
from __future__ import annotations

import json
import os
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .flow_client import FlowClient, FlowError
from .openai_compat import completion_chunks, completion_from_result

PUBLIC_MODEL = os.environ.get("HO_FLOW_MODEL", "GLM-4.7-Flash")
FLOW_MODEL_ID = os.environ.get("FLOW_MODEL_ID", "custom_openai/GLM-4.7-Flash")
DEFAULT_AGENT = "Editor Assistant"

EDITOR_SYSTEM_PROMPT = """You are the read-only Editor Assistant inside Home Office.
You help the signed-in user understand, review, summarize, rewrite and reason about
their current document and the installed apps. You are strictly read-only: never
create, modify, delete, send or schedule anything; you have no write tools.
Use the provided read/grep tools when you need facts from the project. If the user
asks for a change, propose the exact text or steps in your reply instead of
applying them. Keep answers concise, accurate and in the user's language."""


class FlowAIAdapter:
    def __init__(
        self,
        client: FlowClient,
        *,
        token: str,
        agent_id: str = DEFAULT_AGENT,
        public_model: str = PUBLIC_MODEL,
        flow_model: str = FLOW_MODEL_ID,
        api_key: str = "",
        api_base: str = "",
        tools: tuple[str, ...] = ("read", "grep", "web_fetch", "web_search"),
        cwd: str = "/home/frappe/frappe-bench/apps",
        approval_mode: str = "ask",
        max_turns: int = 30,
    ) -> None:
        self.client = client
        self.token = token
        self.agent_id = agent_id
        self.public_model = public_model
        self.flow_model = flow_model
        self.api_key = api_key
        self.api_base = api_base
        self.tools = tuple(tools)
        self.cwd = cwd
        self.approval_mode = approval_mode
        self.max_turns = max_turns
        self._sessions: dict[tuple[str, str, str, str], str] = {}
        self._lock = threading.Lock()

    def _session_config(self, tenant_id: str, user: str, doc: str) -> dict[str, Any]:
        config: dict[str, Any] = {
            "title": f"{self.agent_id} - {doc}"[:200],
            "preset": self.agent_id,
            "model": self.flow_model,
            "system_prompt": EDITOR_SYSTEM_PROMPT,
            "tools": list(self.tools),
            "approval_mode": self.approval_mode,
            "skills_enabled": False,
            "suggest_replies": False,
            "auto_compact": True,
            "max_turns": self.max_turns,
            "cwd": self.cwd,
            "notify_run_ended": False,
            "user_context": {"tenant_id": tenant_id, "user": user, "doc": doc, "agent": self.agent_id},
        }
        if self.api_key:
            config["api_key"] = self.api_key
        if self.api_base:
            config["api_base"] = self.api_base
        return config

    def session(self, tenant_id: str, user: str, doc: str) -> str:
        """One Flow session per (site, user, document); never shared across documents."""
        key = (tenant_id, user, doc, self.agent_id)
        with self._lock:
            sid = self._sessions.get(key)
            if not sid:
                sid = self.client.create_session(self._session_config(tenant_id, user, doc))
                self._sessions[key] = sid
            return sid

    @staticmethod
    def _message_text(messages: list[dict[str, Any]]) -> str:
        for message in reversed(messages or []):
            if message.get("role") != "user":
                continue
            content = message.get("content")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                parts = []
                for part in content:
                    if isinstance(part, dict):
                        parts.append(str(part.get("text") or part.get("content") or ""))
                    elif isinstance(part, str):
                        parts.append(part)
                return "\n".join(p for p in parts if p)
        return ""

    def _tool_calls(self, sid: str, since: int) -> list[dict[str, Any]]:
        calls: list[dict[str, Any]] = []
        seen: set[str] = set()
        try:
            rows = self.client.entries(sid, since)
        except FlowError:
            return calls
        for row in rows:
            if row.get("type") != "assistant_message":
                continue
            for block in row.get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_call":
                    call_id = str(block.get("id") or "")
                    if call_id and call_id in seen:
                        continue
                    if call_id:
                        seen.add(call_id)
                    calls.append({
                        "id": call_id or f"call_{len(calls)}",
                        "name": block.get("name") or block.get("tool") or "",
                        "arguments": block.get("arguments") or block.get("args") or {},
                    })
        return calls

    def complete(self, body: dict[str, Any]) -> dict[str, Any]:
        requested = str(body.get("model") or self.public_model)
        allowed = {self.public_model.lower(): self.public_model, self.flow_model.lower(): self.public_model}
        if requested.lower() in allowed and requested not in (self.public_model, self.flow_model):
            raise ValueError(f"model must be spelled exactly {self.public_model!r} (lowercase loses tool_calls)")
        if requested.lower() not in allowed:
            raise ValueError(f"unknown model {requested!r}; expected {self.public_model!r}")
        if body.get("auto_approve"):
            raise PermissionError("auto-approval is forbidden; approvals require an explicit end-user decision")
        tenant = str(body.get("tenant_id") or body.get("x-tenant-id") or "default")
        user = str(body.get("user") or "Guest")
        if user in ("", "Guest", "Administrator"):
            raise PermissionError("adapter must run as the end user, not Guest or Administrator")
        doc = str(body.get("doc") or body.get("document") or "default")
        message = self._message_text(body.get("messages") or [])
        if not message.strip():
            raise ValueError("messages contain no user text")
        sid = self.session(tenant, user, doc)
        before = self.client.latest_seq(sid)
        summary = self.client.run(sid, message, wait=True)
        if not isinstance(summary, dict):
            summary = {}
        pending = summary.get("pending") or []
        content = str(summary.get("output") or "")
        if pending:
            names = ", ".join(str(p.get("name") or p.get("tool") or p.get("id") or "action")
                              for p in pending if isinstance(p, dict)) or "action"
            content = (content + "\n" if content else "") + f"[approval required: {names}]"
        reason = summary.get("reason") or "done"
        result = {
            "content": content,
            "tool_calls": self._tool_calls(sid, before),
            "approvals": pending,
            "usage": summary.get("usage") or {},
        }
        if body.get("stream"):
            return {"stream": completion_chunks(result, model=self.public_model)}
        return completion_from_result(result, model=self.public_model)

    def models(self) -> dict[str, Any]:
        return {"object": "list", "data": [
            {"id": self.public_model, "object": "model", "owned_by": "flow", "context_window": 0}
        ]}

    def tools(self) -> dict[str, Any]:
        return {"tools": [{"name": name, "description": "Read-only Flow editor tool"} for name in self.tools]}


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
                return self._send(200, {"ok": True, "service": "ho-flow-ai-adapter", "model": adapter.public_model})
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
    client = FlowClient(
        os.environ.get("FLOW_DAEMON_URL", ""),
        os.environ.get("FLOW_DAEMON_SECRET", ""),
        site=os.environ.get("FLOW_SITE_NAME", "office.internal"),
        socket_path=os.environ.get("FLOW_DAEMON_SOCKET") or None,
        timeout=float(os.environ.get("FLOW_HTTP_TIMEOUT", "180")),
    )
    tools = tuple(t.strip() for t in os.environ.get("FLOW_TOOLS", "read,grep,web_fetch,web_search").split(",") if t.strip())
    return FlowAIAdapter(
        client,
        token=os.environ.get("HO_FLOW_ADAPTER_TOKEN", ""),
        agent_id=os.environ.get("HO_FLOW_AGENT_ID", DEFAULT_AGENT),
        public_model=os.environ.get("HO_FLOW_MODEL", PUBLIC_MODEL),
        flow_model=os.environ.get("FLOW_MODEL_ID", FLOW_MODEL_ID),
        api_key=os.environ.get("FLOW_MODEL_API_KEY", ""),
        api_base=os.environ.get("FLOW_MODEL_API_BASE", ""),
        tools=tools,
        cwd=os.environ.get("FLOW_CWD", "/home/frappe/frappe-bench/apps"),
        approval_mode=os.environ.get("FLOW_APPROVAL_MODE", "ask"),
        max_turns=int(os.environ.get("FLOW_MAX_TURNS", "30")),
    )


if __name__ == "__main__":  # pragma: no cover
    import argparse

    parser = argparse.ArgumentParser(description="Flow Option B OpenAI-compatible adapter")
    parser.add_argument("--port", type=int, default=4010)
    args = parser.parse_args()
    srv = serve(from_env(), "0.0.0.0", args.port)
    print(f"ho-flow-ai-adapter listening on {args.port}", flush=True)
    srv.serve_forever()
