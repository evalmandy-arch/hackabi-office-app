"""Real cell agent + Vault/OpenBao SecretStore tests."""
import json
import os
import threading
import unittest
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from phase1.cell.agent import CellAgent, serve
from phase1.cell.fake import FakeCellAgent
from phase1.cell.persistence import IdempotencyCache
from phase1.cell.protocol import AgentClient, Envelope
from phase1.cell.secrets import MemorySecretStore, VaultSecretStore


class FakeVault(BaseHTTPRequestHandler):
    """Minimal KV v2 + AppRole server for testing VaultSecretStore."""
    data = {}
    log_message = lambda self, *_: None  # noqa: E731

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
        if self.path == "/v1/auth/approle/login":
            assert body == {"role_id": "role", "secret_id": "secret"}
            return self._send(200, {"auth": {"client_token": "approle-token"}})
        path = self.path.rsplit("/data/", 1)[-1]
        entry = self.data.setdefault(path, {"current_version": 0, "versions": {}})
        entry["current_version"] += 1
        entry["versions"][entry["current_version"]] = body["data"]["value"]
        self._send(200, {"data": {"version": entry["current_version"]}})

    def do_GET(self):  # noqa: N802
        if "/metadata/" in self.path:
            path = self.path.rsplit("/metadata/", 1)[-1]
            return self._send(200, {"data": {"current_version": self.data.get(path, {}).get("current_version", 0)}})
        path = self.path.rsplit("/data/", 1)[-1].split("?")[0]
        entry = self.data[path]
        version = int(self.path.split("version=")[-1]) if "version=" in self.path else entry["current_version"]
        self._send(200, {"data": {"data": {"value": entry["versions"][version]}}})

    def _send(self, status, payload):
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(raw)


class RealCellTests(unittest.TestCase):
    def test_vault_secret_store_kv_v2_and_approle(self):
        FakeVault.data = {}
        srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeVault)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{srv.server_port}"
            store = VaultSecretStore(url, token="initial-token")
            ref = store.put("cell-0/agent", "s1")
            self.assertEqual(store.get(ref), "s1")
            ref2 = store.rotate(ref, "s2")
            self.assertEqual(store.get(ref), "s1")
            self.assertEqual(store.get(ref2), "s2")
            os.environ["VAULT_ROLE_ID"] = "role"
            os.environ["VAULT_SECRET_ID"] = "secret"
            try:
                store2 = VaultSecretStore(url, token="")
            finally:
                os.environ.pop("VAULT_ROLE_ID", None)
                os.environ.pop("VAULT_SECRET_ID", None)
            self.assertEqual(store2.token, "approle-token")
            self.assertEqual(store2.get(ref2), "s2")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_agent_resolves_secret_from_store_and_persists_idempotency(self):
        import tempfile
        from phase1.cell.protocol import canonical_body, sign
        store = MemorySecretStore()
        ref = store.put("cell-0/agent", "cell-secret")
        backend = FakeCellAgent()
        with tempfile.TemporaryDirectory() as tmp:
            cache_path = tmp + "/idem.sqlite"
            agent = CellAgent(secret_store=store, secret_ref=ref, backend=backend, cache_path=cache_path)
            srv = serve(agent, "127.0.0.1", 0)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                client = AgentClient(f"http://127.0.0.1:{srv.server_port}", "cell-secret")
                env = Envelope(str(uuid.uuid4()), "t_07aaaaaaaaaa", "site.create",
                               {"site_name": "t_07aaaaaaaaaa.internal"})
                self.assertEqual(client.call(env), {"site_name": "t_07aaaaaaaaaa.internal"})
                self.assertEqual(len(backend.operations), 1)
                # Restart with a fresh backend but the same SQLite cache: replay is a no-op.
                fresh = FakeCellAgent()
                agent2 = CellAgent(secret_store=store, secret_ref=ref, backend=fresh, cache_path=cache_path)
                raw = canonical_body(env)
                import time
                ts = str(int(time.time()))
                status, response = agent2.handle(raw, sign("cell-secret", ts, raw), ts)
                self.assertEqual(status, 200)
                self.assertEqual(response["result"], {"site_name": "t_07aaaaaaaaaa.internal"})
                self.assertEqual(fresh.operations, [])
                # Unsigned request is still refused even for a cached key.
                self.assertEqual(agent2.handle(raw, None, ts)[0], 401)
                agent.cache.db.close()
                agent2.cache.db.close()
            finally:
                srv.shutdown()
                srv.server_close()

    def test_sqlite_idempotency_cache_ttl(self):
        cache = IdempotencyCache(":memory:")
        cache.put("k", 200, {"ok": True})
        self.assertEqual(cache.get("k"), (200, {"ok": True}))
        cache.db.execute("UPDATE responses SET created_at=0")
        cache.db.commit()
        self.assertIsNone(cache.get("k"))


if __name__ == "__main__":
    unittest.main()
