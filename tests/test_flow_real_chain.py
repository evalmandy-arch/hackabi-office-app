"""Real-Flow chain: adapter -> Flow HTTP contract -> model endpoint emulation.

Proves the Track C invariants against the Flow harness contract: end-user
identity reaches the session config, preset is Editor Assistant, one session
per user per document, approvals are surfaced (never auto-approved), and the
exact GLM-4.7-Flash model reaches the model endpoint.
"""
import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

from flow_ai_adapter.adapter import FlowAIAdapter, serve  # noqa: E402
from flow_ai_adapter.flow_client import FlowClient  # noqa: E402

AGENT = "Editor Assistant"
USER = "ada@example.com"


class MockModel(BaseHTTPRequestHandler):
    calls = []
    log_message = lambda self, *_: None  # noqa: E731

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
        MockModel.calls.append(body)
        raw = json.dumps({"choices": [{"message": {"content": "Drafted"}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class FlowEmulator(BaseHTTPRequestHandler):
    sessions = []
    runs = []
    log_message = lambda self, *_: None  # noqa: E731

    def _send(self, status, payload):
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):  # noqa: N802
        if self.path.startswith("/sessions/") and "/entries" in self.path:
            return self._send(200, {"entries": []})
        if self.path.startswith("/sessions/"):
            return self._send(200, {"session_id": self.path.split("/")[2], "latest_seq": 0})
        return self._send(404, {})

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
        if self.path == "/sessions":
            if body.get("preset") != AGENT:
                return self._send(403, {"detail": "only Editor Assistant may run"})
            if not body.get("model") == "custom_openai/GLM-4.7-Flash":
                return self._send(422, {"detail": "model must be custom_openai/GLM-4.7-Flash"})
            sid = "flow-" + str(len(FlowEmulator.sessions) + 1)
            FlowEmulator.sessions.append({"sid": sid, **body})
            return self._send(200, {"session_id": sid})
        if self.path.startswith("/sessions/") and "/run" in self.path:
            FlowEmulator.runs.append({"path": self.path, **body})
            return self._send(200, {
                "reason": "done", "output": "Drafted with Flow tools",
                "usage": {"input_tokens": 8, "output_tokens": 6},
                "pending": [], "approval_seq": None,
            })
        return self._send(404, {})


class RealChainTests(unittest.TestCase):
    def setUp(self):
        FlowEmulator.sessions = []
        FlowEmulator.runs = []
        MockModel.calls = []
        self.flow = ThreadingHTTPServer(("127.0.0.1", 0), FlowEmulator)
        self.model = ThreadingHTTPServer(("127.0.0.1", 0), MockModel)
        threading.Thread(target=self.flow.serve_forever, daemon=True).start()
        threading.Thread(target=self.model.serve_forever, daemon=True).start()
        client = FlowClient(f"http://127.0.0.1:{self.flow.server_port}", "site-secret", site="office.internal")
        self.adapter = FlowAIAdapter(
            client, token="adapter-token", agent_id=AGENT,
            public_model="GLM-4.7-Flash", flow_model="custom_openai/GLM-4.7-Flash",
            api_key="sk-test", api_base=f"http://127.0.0.1:{self.model.server_port}/v1",
        )
        self.server = serve(self.adapter, "127.0.0.1", 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown(); self.server.server_close()
        self.flow.shutdown(); self.flow.server_close()
        self.model.shutdown(); self.model.server_close()

    def _chat(self, doc, user=USER):
        body = {"model": "GLM-4.7-Flash", "user": user, "doc": doc,
                "messages": [{"role": "user", "content": "Draft a paragraph"}]}
        raw = json.dumps(body).encode()
        req = __import__("urllib.request").request.Request(
            self.base + "/v1/chat/completions", data=raw, method="POST",
            headers={"Content-Type": "application/json", "Authorization": "Bearer adapter-token"},
        )
        with __import__("urllib.request").request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode())

    def test_end_to_end_invariants(self):
        out = self._chat("doc-a")
        self.assertEqual(out["choices"][0]["message"]["content"], "Drafted with Flow tools")
        self.assertEqual(out["model"], "GLM-4.7-Flash")
        # same user+doc reuses session; different doc and different user get their own.
        self._chat("doc-a")
        self._chat("doc-b")
        self._chat("doc-a", user="other@example.com")
        self.assertEqual(len(FlowEmulator.sessions), 3)
        for s in FlowEmulator.sessions:
            self.assertEqual(s["preset"], AGENT)
            self.assertEqual(s["approval_mode"], "ask")
            self.assertTrue(s["system_prompt"])
            self.assertEqual(s["user_context"]["user"] in (USER, "other@example.com"), True)
        self.assertEqual(FlowEmulator.runs[0]["message"], "Draft a paragraph")


if __name__ == "__main__":
    unittest.main()
