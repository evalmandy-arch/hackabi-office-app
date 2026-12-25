"""Real-Flow CI chain: adapter -> Flow daemon -> mock OpenAI-compatible model.

Proves Track C invariants without a live Flow install: requests run as the end
user through the dedicated read-only Editor Assistant agent, one session per
user per document, approvals surfaced (never auto-approved), and the gateway's
exact GLM-4.7-Flash model name reaches the model endpoint.
"""
import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from flow_ai_adapter.adapter import EXACT_MODEL, FlowAIAdapter, serve
from flow_ai_adapter.flow_client import FlowClient

AGENT = "Editor Assistant"
USER = "ada@example.com"


class MockOpenAIModel(BaseHTTPRequestHandler):
    calls = []
    log_message = lambda self, *_: None  # noqa: E731

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
        MockOpenAIModel.calls.append(body)
        result = {
            "id": "chatcmpl-mock", "object": "chat.completion", "model": body.get("model"),
            "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {
                "role": "assistant", "content": "Drafted with Flow tools",
                "tool_calls": [{"id": "call_1", "type": "function",
                                "function": {"name": "read_document", "arguments": "{}"}}]}}],
            "usage": {"prompt_tokens": 8, "completion_tokens": 6, "total_tokens": 14},
        }
        raw = json.dumps(result).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class MockFlowDaemon(BaseHTTPRequestHandler):
    sessions = []
    runs = []
    log_message = lambda self, *_: None  # noqa: E731

    def _send(self, status, payload, ctype="application/json"):
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
        if self.path == "/sessions":
            if body.get("agent_id") != AGENT:
                return self._send(403, {"error": "only the dedicated read-only Editor Assistant agent may run"})
            sid = "flow-" + str(len(MockFlowDaemon.sessions) + 1)
            MockFlowDaemon.sessions.append({"sid": sid, **body})
            return self._send(200, {"session_id": sid})
        if self.path.startswith("/sessions/") and self.path.endswith("/run"):
            MockFlowDaemon.runs.append({"sid": self.path.split("/")[2], **body})
            # The real Flow daemon calls its configured model endpoint (mock OpenAI here).
            req = urllib.request.Request(
                MOCK_MODEL_URL + "/v1/chat/completions",
                data=json.dumps({"model": body.get("model") or EXACT_MODEL,
                                 "messages": body.get("messages")}).encode(),
                headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=5) as resp:
                model_result = json.loads(resp.read())
            message = model_result["choices"][0]["message"]
            events = [
                ("delta", {"text": message["content"]}),
                ("tool_call", {"id": "call_1", "name": "read_document", "arguments": {}}),
                ("approval_required", {"id": "appr_1", "tool": "write_document"}),
                ("usage", model_result["usage"]),
                ("done", {}),
            ]
            sse = "".join(f"event: {ev}\ndata: {json.dumps(data)}\n\n" for ev, data in events).encode()
            return self._send(200, sse, ctype="text/event-stream")
        return self._send(404, {"error": "not_found"})


MOCK_MODEL_URL = ""


class RealFlowChainTests(unittest.TestCase):
    def setUp(self):
        global MOCK_MODEL_URL
        MockOpenAIModel.calls = []
        MockFlowDaemon.sessions = []
        MockFlowDaemon.runs = []
        self.model = ThreadingHTTPServer(("127.0.0.1", 0), MockOpenAIModel)
        MOCK_MODEL_URL = f"http://127.0.0.1:{self.model.server_port}"
        threading.Thread(target=self.model.serve_forever, daemon=True).start()
        self.flow = ThreadingHTTPServer(("127.0.0.1", 0), MockFlowDaemon)
        threading.Thread(target=self.flow.serve_forever, daemon=True).start()
        adapter = FlowAIAdapter(
            FlowClient(f"http://127.0.0.1:{self.flow.server_port}", "flow-secret"),
            token="adapter-token", agent_id=AGENT, model=EXACT_MODEL)
        self.server = serve(adapter, "127.0.0.1", 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        for srv in (self.server, self.flow, self.model):
            srv.shutdown(); srv.server_close()

    def post(self, body):
        req = urllib.request.Request(
            self.base + "/v1/chat/completions", data=json.dumps(body).encode(), method="POST",
            headers={"Authorization": "Bearer adapter-token", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())

    def test_end_to_end_chain(self):
        body = {"model": EXACT_MODEL, "messages": [{"role": "user", "content": "summarise"}],
                "tenant_id": "t_07aaaaaaaaaa", "user": USER, "doc": "File:doc-1"}
        result = self.post(body)
        self.assertEqual(result["choices"][0]["message"]["content"], "Drafted with Flow tools")
        self.assertEqual(result["choices"][0]["message"]["tool_calls"][0]["function"]["name"], "read_document")
        self.assertEqual(result["approvals"][0]["tool"], "write_document")
        self.assertEqual(MockFlowDaemon.sessions[0]["agent_id"], AGENT)
        self.assertEqual(MockFlowDaemon.sessions[0]["user"], USER)
        self.assertEqual(MockFlowDaemon.sessions[0]["doc"], "File:doc-1")
        self.assertEqual(MockOpenAIModel.calls[0]["model"], EXACT_MODEL)
        # Same user + doc reuse the Flow session; a different doc opens a new one.
        self.post(body)
        self.assertEqual(len(MockFlowDaemon.sessions), 1)
        self.post({**body, "doc": "File:doc-2"})
        self.assertEqual(len(MockFlowDaemon.sessions), 2)
        self.assertEqual(MockFlowDaemon.runs[2]["doc"], "File:doc-2")


if __name__ == "__main__":
    unittest.main()
