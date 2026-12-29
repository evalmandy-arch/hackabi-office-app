"""Option B tests: Flow session reuse, SSE->OpenAI chunks, tool calls and auth."""
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from flow_ai_adapter.adapter import EXACT_MODEL, FlowAIAdapter, serve
from flow_ai_adapter.flow_client import FlowClient, parse_sse


class FakeFlowDaemon(BaseHTTPRequestHandler):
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

    def do_GET(self):  # noqa: N802
        if self.path == "/api/models":
            return self._send(200, {"models": [{"id": EXACT_MODEL, "object": "model"}]})
        if self.path == "/api/tools":
            return self._send(200, {"tools": [{"name": "read_document"}, {"name": "write_document"}]})
        return self._send(404, {"error": "not_found"})

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
        if self.path == "/sessions":
            sid = "sess-" + str(len(FakeFlowDaemon.sessions) + 1)
            FakeFlowDaemon.sessions.append({"sid": sid, **body})
            return self._send(200, {"session_id": sid})
        if self.path.startswith("/sessions/") and self.path.endswith("/run"):
            FakeFlowDaemon.runs.append({"sid": self.path.split("/")[2], **body})
            events = "\n".join([
                "event: delta",
                'data: {"text": "Hello "}',
                "",
                "event: delta",
                'data: {"text": "from Flow"}',
                "",
                "event: tool_call",
                'data: {"id": "call_1", "name": "read_document", "arguments": {"id": "doc-1"}}',
                "",
                "event: approval_required",
                'data: {"id": "appr_1", "tool": "write_document"}',
                "",
                "event: usage",
                'data: {"prompt_tokens": 12, "completion_tokens": 5, "total_tokens": 17}',
                "",
                "event: done",
                'data: {}',
                "",
            ]).encode()
            return self._send(200, events, ctype="text/event-stream")
        return self._send(404, {"error": "not_found"})


class FlowAdapterTests(unittest.TestCase):
    def setUp(self):
        FakeFlowDaemon.sessions = []
        FakeFlowDaemon.runs = []
        self.daemon = ThreadingHTTPServer(("127.0.0.1", 0), FakeFlowDaemon)
        threading.Thread(target=self.daemon.serve_forever, daemon=True).start()
        self.client = FlowClient(f"http://127.0.0.1:{self.daemon.server_port}", "flow-secret")
        self.adapter = FlowAIAdapter(self.client, token="adapter-token", agent_id="editor-agent",
                                     model=EXACT_MODEL)
        self.server = serve(self.adapter, "127.0.0.1", 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown(); self.server.server_close()
        self.daemon.shutdown(); self.daemon.server_close()

    def request(self, method, path, body=None, token="adapter-token"):
        import urllib.error, urllib.request
        raw = json.dumps(body).encode() if body is not None else None
        headers = {"Authorization": "Bearer " + token}
        if raw is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=raw, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, resp.read().decode()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode()

    def test_non_streaming_completion_and_session_reuse(self):
        body = {"model": EXACT_MODEL, "messages": [{"role": "user", "content": "hi"}],
                "tenant_id": "t_07aaaaaaaaaa", "user": "alice", "doc": "File:doc-1",
                "tools": [{"type": "function", "function": {"name": "read_document"}}]}
        status, raw = self.request("POST", "/v1/chat/completions", body)
        self.assertEqual(status, 200)
        result = json.loads(raw)
        self.assertEqual(result["object"], "chat.completion")
        self.assertEqual(result["choices"][0]["message"]["content"], "Hello from Flow")
        self.assertEqual(result["choices"][0]["message"]["tool_calls"][0]["function"]["name"], "read_document")
        self.assertEqual(result["choices"][0]["finish_reason"], "tool_calls")
        self.assertEqual(result["usage"]["total_tokens"], 17)
        self.assertEqual(len(result["approvals"]), 1)
        # Second call reuses the Flow session.
        self.assertEqual(self.request("POST", "/v1/chat/completions", body)[0], 200)
        self.assertEqual(len(FakeFlowDaemon.sessions), 1)
        self.assertEqual(len(FakeFlowDaemon.runs), 2)

    def test_one_session_per_user_per_document_and_no_auto_approve(self):
        base = {"model": EXACT_MODEL, "messages": [{"role": "user", "content": "hi"}],
                "tenant_id": "t_07aaaaaaaaaa", "user": "alice"}
        self.assertEqual(self.request("POST", "/v1/chat/completions", {**base, "doc": "File:doc-1"})[0], 200)
        self.assertEqual(self.request("POST", "/v1/chat/completions", {**base, "doc": "File:doc-2"})[0], 200)
        self.assertEqual(len(FakeFlowDaemon.sessions), 2)
        self.assertEqual({s["doc"] for s in FakeFlowDaemon.sessions}, {"File:doc-1", "File:doc-2"})
        self.assertEqual(self.request("POST", "/v1/chat/completions",
                                      {**base, "doc": "File:doc-1", "auto_approve": True})[0], 403)
        self.assertEqual(self.request("POST", "/v1/chat/completions",
                                      {**base, "user": "Administrator", "doc": "File:doc-1"})[0], 403)

    def test_streaming_chunks(self):
        body = {"model": EXACT_MODEL, "messages": [{"role": "user", "content": "hi"}],
                "user": "alice", "doc": "File:doc-1", "stream": True}
        status, raw = self.request("POST", "/v1/chat/completions", body)
        self.assertEqual(status, 200)
        chunks = [json.loads(line[6:]) for line in raw.splitlines() if line.startswith("data: ") and line != "data: [DONE]"]
        self.assertEqual(chunks[0]["object"], "chat.completion.chunk")
        self.assertEqual("".join(c["choices"][0]["delta"].get("content", "") for c in chunks[:2]),
                         "Hello from Flow")
        self.assertEqual(chunks[2]["choices"][0]["delta"]["tool_calls"][0]["function"]["name"], "read_document")
        self.assertEqual(chunks[-1]["choices"][0]["finish_reason"], "tool_calls")

    def test_auth_models_tools_and_exact_model_casing(self):
        self.assertEqual(self.request("GET", "/v1/models", token="wrong")[0], 401)
        self.assertEqual(json.loads(self.request("GET", "/v1/models")[1])["data"][0]["id"], EXACT_MODEL)
        self.assertEqual(len(json.loads(self.request("GET", "/mcp-rest/tools/list")[1])["tools"]), 2)
        body = {"model": EXACT_MODEL.lower(), "messages": []}
        self.assertEqual(self.request("POST", "/v1/chat/completions", body)[0], 422)

    def test_parse_sse(self):
        events = list(parse_sse(b'event: delta\ndata: {"text": "ok"}\n\n'))
        self.assertEqual(events[0].event, "delta")
        self.assertEqual(events[0].data["text"], "ok")


if __name__ == "__main__":
    unittest.main()
