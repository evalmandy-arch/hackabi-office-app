"""Option B tests against the real Flow harness HTTP contract."""
import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

from flow_ai_adapter.adapter import FlowAIAdapter, serve  # noqa: E402
from flow_ai_adapter.flow_client import FlowClient  # noqa: E402


class FakeFlowDaemon(BaseHTTPRequestHandler):
    sessions = []
    runs = []
    configs = []
    log_message = lambda self, *_: None  # noqa: E731

    def _send(self, status, payload, ctype="application/json"):
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):  # noqa: N802
        if self.path.startswith("/sessions/") and self.path.endswith("/entries?path=all&since=0"):
            sid = self.path.split("/")[2]
            return self._send(200, {"entries": [
                {"type": "run_started", "run_id": "r1"},
                {"type": "assistant_message", "content": [
                    {"type": "text", "text": "Hello from Flow"},
                    {"type": "tool_call", "id": "call_1", "name": "read", "arguments": {"path": "x"}},
                ]},
                {"type": "run_ended", "reason": "done"},
            ]})
        if self.path.startswith("/sessions/"):
            return self._send(200, {"session_id": self.path.split("/")[2], "latest_seq": 0})
        return self._send(404, {"detail": "not_found"})

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
        if self.headers.get("Authorization") != "Bearer flow-secret" or self.headers.get("X-Flow-Site") != "office.internal":
            return self._send(401, {"detail": "unauthorized"})
        if self.path == "/sessions":
            sid = "sess-" + str(len(FakeFlowDaemon.sessions) + 1)
            FakeFlowDaemon.sessions.append(body)
            FakeFlowDaemon.configs.append(body)
            return self._send(200, {"session_id": sid, "config": {}})
        if self.path.startswith("/sessions/") and "/run" in self.path:
            sid = self.path.split("/")[2]
            FakeFlowDaemon.runs.append({"sid": sid, **body})
            return self._send(200, {
                "reason": "done", "output": "Hello from Flow",
                "usage": {"input_tokens": 12, "output_tokens": 5},
                "pending": [], "approval_seq": None,
            })
        if self.path.startswith("/sessions/") and self.path.endswith("/entries"):
            return self._send(200, {"entries": []})
        return self._send(404, {"detail": "not_found"})


class FlowAdapterTests(unittest.TestCase):
    def setUp(self):
        FakeFlowDaemon.sessions = []
        FakeFlowDaemon.runs = []
        FakeFlowDaemon.configs = []
        self.daemon = ThreadingHTTPServer(("127.0.0.1", 0), FakeFlowDaemon)
        threading.Thread(target=self.daemon.serve_forever, daemon=True).start()
        self.client = FlowClient(
            f"http://127.0.0.1:{self.daemon.server_port}", "flow-secret",
            site="office.internal",
        )
        self.adapter = FlowAIAdapter(
            self.client, token="adapter-token", agent_id="Editor Assistant",
            public_model="GLM-4.7-Flash", flow_model="custom_openai/GLM-4.7-Flash",
            api_key="sk-test", api_base="https://api.z.ai/api/paas/v4",
        )
        self.server = serve(self.adapter, "127.0.0.1", 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown(); self.server.server_close()
        self.daemon.shutdown(); self.daemon.server_close()

    def request(self, method, path, body=None, token="adapter-token"):
        raw = json.dumps(body).encode() if body is not None else None
        req = __import__("urllib.request").request.Request(
            self.base + path, data=raw, method=method,
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
        )
        try:
            with __import__("urllib.request").request.urlopen(req, timeout=5) as resp:
                return resp.status, resp.read().decode()
        except __import__("urllib.error").error.HTTPError as exc:
            return exc.code, exc.read().decode()

    def _chat(self, **extra):
        body = {
            "model": "GLM-4.7-Flash", "user": "ada@example.com", "doc": "doc-1",
            "messages": [{"role": "user", "content": "Summarize this"}],
        }
        body.update(extra)
        return self.request("POST", "/v1/chat/completions", body)

    def test_session_reuse_per_document_and_completion(self):
        status, raw = self._chat()
        self.assertEqual(status, 200, raw)
        out = json.loads(raw)
        self.assertEqual(out["choices"][0]["message"]["content"], "Hello from Flow")
        self.assertEqual(out["choices"][0]["finish_reason"], "tool_calls")
        self.assertEqual(out["usage"], {"prompt_tokens": 12, "completion_tokens": 5, "total_tokens": 17})
        cfg = FakeFlowDaemon.configs[0]
        self.assertEqual(cfg["model"], "custom_openai/GLM-4.7-Flash")
        self.assertEqual(cfg["api_key"], "sk-test")
        self.assertEqual(cfg["approval_mode"], "ask")
        self.assertEqual(cfg["tools"], ["read", "grep", "web_fetch", "web_search"])
        self.assertEqual(cfg["preset"], "Editor Assistant")
        # same user+doc reuses the session; a different doc gets a new one
        status, _ = self._chat()
        self.assertEqual(status, 200)
        status, _ = self._chat(doc="doc-2")
        self.assertEqual(status, 200)
        self.assertEqual(len(FakeFlowDaemon.sessions), 2)
        self.assertEqual(len(FakeFlowDaemon.runs), 3)

    def test_streaming_chunks(self):
        status, raw = self._chat(stream=True)
        self.assertEqual(status, 200, raw)
        self.assertIn("chat.completion.chunk", raw)
        self.assertIn("Hello from Flow", raw)
        self.assertIn("[DONE]", raw)

    def test_model_casing_and_guardrails(self):
        status, raw = self._chat(model="glm-4.7-flash")
        self.assertEqual(status, 422, raw)
        status, raw = self._chat(auto_approve=True)
        self.assertEqual(status, 403, raw)
        status, raw = self._chat(user="Guest")
        self.assertEqual(status, 403, raw)
        status, raw = self._chat(user="Administrator")
        self.assertEqual(status, 403, raw)
        status, raw = self.request("GET", "/v1/models")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["data"][0]["id"], "GLM-4.7-Flash")
        status, raw = self.request("GET", "/v1/models", token="wrong")
        self.assertEqual(status, 401)

    def test_approval_required_is_surfaced(self):
        # Patch the fake daemon response to return a pending approval.
        orig = FakeFlowDaemon.do_POST

        def pending(self, *a, **k):
            if self.path.endswith("/run?wait=true"):
                self.rfile.read(int(self.headers.get("Content-Length", "0")))
                return self._send(200, {
                    "reason": "paused", "output": "",
                    "usage": {}, "pending": [{"id": "c1", "name": "web_fetch", "args": {}}],
                    "approval_seq": 3,
                })
            return orig(self, *a, **k)
        FakeFlowDaemon.do_POST = pending
        try:
            status, raw = self._chat()
            self.assertEqual(status, 200, raw)
            out = json.loads(raw)
            self.assertIn("approval required", out["choices"][0]["message"]["content"])
            self.assertEqual(out["approvals"][0]["name"], "web_fetch")
        finally:
            FakeFlowDaemon.do_POST = orig


if __name__ == "__main__":
    unittest.main()
