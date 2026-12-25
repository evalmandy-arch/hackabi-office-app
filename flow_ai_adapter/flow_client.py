"""Client for Flow's own session/SSE daemon (site1.local host bench)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Iterator


class FlowError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass
class FlowEvent:
    event: str
    data: dict[str, Any] = field(default_factory=dict)


def parse_sse(raw: bytes) -> Iterator[FlowEvent]:
    """Parse `event:` / `data:` frames from Flow's SSE stream."""
    event = "message"
    lines: list[str] = []
    for line in raw.decode("utf-8", errors="replace").splitlines():
        if line == "":
            if lines:
                payload = "\n".join(lines)
                try:
                    data = json.loads(payload)
                except ValueError:
                    data = {"text": payload}
                yield FlowEvent(event, data if isinstance(data, dict) else {"value": data})
            event, lines = "message", []
            continue
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            lines.append(line[5:].lstrip())
    if lines:
        try:
            data = json.loads("\n".join(lines))
        except ValueError:
            data = {"text": "\n".join(lines)}
        yield FlowEvent(event, data if isinstance(data, dict) else {"value": data})


class FlowClient:
    def __init__(self, base_url: str, secret: str, *, timeout: float = 90.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.secret = secret
        self.timeout = timeout

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None,
                 *, stream: bool = False) -> Any:
        raw = json.dumps(body).encode() if body is not None else None
        headers = {"Authorization": "Bearer " + self.secret, "Accept": "text/event-stream, application/json"}
        if raw is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(f"{self.base_url}{path}", data=raw, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                content = resp.read()
        except urllib.error.HTTPError as exc:
            raise FlowError(exc.code, exc.read().decode("utf-8", errors="replace")[:300]) from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise FlowError(503, str(exc)) from exc
        return content if stream else json.loads(content or b"{}")

    def create_session(self, *, agent_id: str, tenant_id: str, user: str,
                       doc: str = "") -> str:
        body = {"agent_id": agent_id, "tenant_id": tenant_id, "user": user, "doc": doc}
        result = self._request("POST", "/sessions", body)
        sid = result.get("session_id") or result.get("sid") or result.get("id")
        if not sid:
            raise FlowError(502, "Flow /sessions returned no session_id")
        return str(sid)

    def run_session(self, sid: str, *, messages: list[dict[str, Any]],
                    tools: list[dict[str, Any]] | None = None,
                    model: str = "", user: str = "", doc: str = "") -> bytes:
        body: dict[str, Any] = {"messages": messages}
        if tools:
            body["tools"] = tools
        if model:
            body["model"] = model
        if user:
            body["user"] = user
        if doc:
            body["doc"] = doc
        return self._request("POST", f"/sessions/{sid}/run", body, stream=True)

    def models(self) -> list[dict[str, Any]]:
        try:
            return self._request("GET", "/api/models").get("models", [])
        except FlowError:
            return []

    def tools(self) -> list[dict[str, Any]]:
        try:
            return self._request("GET", "/api/tools").get("tools", [])
        except FlowError:
            return []
