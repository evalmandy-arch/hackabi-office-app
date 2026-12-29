"""HTTP/unix-socket client for the real Flow harness daemon (flow_harness).

The Flow daemon serves JSON over loopback TCP or a unix socket. In the
deployed multi-tenant profile it authenticates with the site's
``flow_server_secret`` as Bearer and routes a request by ``X-Flow-Site``.
"""
from __future__ import annotations

import http.client
import json
import os
import socket
import urllib.error
import urllib.parse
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
    """Parse `event:` / `data:` SSE frames (used for compatibility/tests)."""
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


class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, socket_path: str, timeout: float) -> None:
        super().__init__("localhost", timeout=timeout)
        self.socket_path = socket_path

    def connect(self) -> None:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self.socket_path)
        self.sock = sock


class FlowClient:
    """Talk to one Flow daemon as one site. Supports loopback HTTP or a unix socket."""

    def __init__(
        self,
        base_url: str = "",
        secret: str = "",
        *,
        site: str = "office.internal",
        timeout: float = 180.0,
        socket_path: str | None = None,
    ) -> None:
        if base_url.startswith("unix://"):
            socket_path = socket_path or base_url[len("unix://"):]
            base_url = ""
        self.base_url = (base_url or "").rstrip("/")
        self.socket_path = socket_path or os.environ.get("FLOW_DAEMON_SOCKET") or ""
        self.secret = secret
        self.site = site
        self.timeout = timeout

    def _headers(self, raw: bytes | None) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "X-Flow-Site": self.site,
        }
        if self.secret:
            headers["Authorization"] = "Bearer " + self.secret
        if raw is not None:
            headers["Content-Type"] = "application/json"
        return headers

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        raw = json.dumps(body).encode() if body is not None else None
        headers = self._headers(raw)
        if self.socket_path:
            conn = _UnixHTTPConnection(self.socket_path, self.timeout)
            try:
                conn.request(method, path, body=raw, headers=headers)
                resp = conn.getresponse()
                data = resp.read()
                status = resp.status
            except OSError as exc:
                raise FlowError(503, f"flow daemon socket unavailable: {exc}") from exc
            finally:
                conn.close()
            if status >= 400:
                raise FlowError(status, data.decode("utf-8", errors="replace")[:600])
            return json.loads(data or b"{}")
        if not self.base_url:
            raise FlowError(503, "no Flow daemon URL or socket configured")
        req = urllib.request.Request(f"{self.base_url}{path}", data=raw, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode() or "{}")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:600]
            raise FlowError(exc.code, detail) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise FlowError(503, str(exc)) from exc

    @staticmethod
    def _sid(path_sid: str) -> str:
        return urllib.parse.quote(path_sid, safe="")

    def create_session(self, config: dict[str, Any]) -> str:
        result = self._request("POST", "/sessions", config)
        sid = result.get("session_id") or result.get("id")
        if not sid:
            raise FlowError(502, "Flow /sessions returned no session_id")
        return str(sid)

    def latest_seq(self, sid: str) -> int:
        try:
            result = self._request("GET", f"/sessions/{self._sid(sid)}")
            return int(result.get("latest_seq") or 0)
        except (FlowError, ValueError, TypeError):
            return 0

    def run(self, sid: str, message: str, *, wait: bool = True) -> dict[str, Any]:
        suffix = "?wait=true" if wait else ""
        return self._request("POST", f"/sessions/{self._sid(sid)}/run{suffix}", {"message": message})

    def entries(self, sid: str, since: int = 0) -> list[dict[str, Any]]:
        path = f"/sessions/{self._sid(sid)}/entries?path=all&since={int(since)}"
        result = self._request("GET", path)
        rows = result.get("entries") if isinstance(result, dict) else None
        return rows if isinstance(rows, list) else []

    def healthz(self) -> dict[str, Any]:
        return self._request("GET", "/healthz")
