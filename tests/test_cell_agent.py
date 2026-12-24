import os
import tempfile
import threading
import unittest
import uuid

from phase1.cell.agent import CellAgent, serve
from phase1.cell.fake import FakeCellAgent
from phase1.cell.protocol import AgentClient, Envelope, sign, verify_request
from phase1.cell.secrets import FileSecretStore, MemorySecretStore, parse_ref


class CellTests(unittest.TestCase):
    def test_signature_and_replay_window(self):
        secret = "cell-secret"
        env = Envelope("r1", "t_acme00000001", "site.create", {"site_name": "t_acme00000001.internal"})
        raw = __import__("json").dumps(env.to_dict(), sort_keys=True, separators=(",", ":")).encode()
        ts = str(int(__import__("time").time()))
        sig = sign(secret, ts, raw)
        self.assertEqual(verify_request(secret, raw, sig, ts)["operation"], "site.create")
        with self.assertRaises(Exception):
            verify_request(secret, raw, sig, str(int(ts) - 1000))
        with self.assertRaises(Exception):
            verify_request("wrong", raw, sig, ts)

    def test_memory_secret_store(self):
        store = MemorySecretStore()
        ref = store.put("cell/0/oauth", "s3cr3t")
        self.assertEqual(parse_ref(ref), ("memory", "cell/0/oauth", 1))
        self.assertEqual(store.get(ref), "s3cr3t")
        ref2 = store.rotate(ref, "rotated")
        self.assertEqual(store.get(ref2), "rotated")
        store.delete(ref2)
        self.assertNotIn(("cell/0/oauth", 2), store._data)

    def test_file_store_refuses_production(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = os.environ.get("ENV")
            os.environ["ENV"] = "production"
            try:
                with self.assertRaises(RuntimeError):
                    FileSecretStore(tmp)
            finally:
                if old is None:
                    os.environ.pop("ENV", None)
                else:
                    os.environ["ENV"] = old
            store = FileSecretStore(tmp)
            ref = store.put("cell/0/key", "value")
            self.assertEqual(store.get(ref), "value")
            if os.name == "posix":
                for name in os.listdir(tmp):
                    self.assertEqual(os.stat(os.path.join(tmp, name)).st_mode & 0o777, 0o600)

    def test_fake_agent_idempotency_and_allowlist(self):
        agent = FakeCellAgent()
        env = Envelope(str(uuid.uuid4()), "t_acme00000001", "site.create", {"site_name": "t_acme00000001.internal"})
        first = agent.call(env)
        second = agent.call(env)
        self.assertTrue(first["ok"] and second["ok"])
        self.assertEqual(len(agent.operations), 1)
        bad = Envelope(str(uuid.uuid4()), "t_acme00000001", "shell.exec", {})
        self.assertFalse(agent.call(bad)["ok"])

    def test_https_signed_client_roundtrip(self):
        secret = "local-test-secret"
        backend = FakeCellAgent()
        server = serve(CellAgent(secret, backend), "127.0.0.1", 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            client = AgentClient(f"http://127.0.0.1:{server.server_port}", secret)
            env = Envelope(str(uuid.uuid4()), "t_acme00000001", "site.create", {"site_name": "t_acme00000001.internal"})
            self.assertEqual(client.call(env), {"site_name": "t_acme00000001.internal"})
            self.assertEqual(client.call(env), {"site_name": "t_acme00000001.internal"})
            self.assertEqual(len(backend.operations), 1)
            with self.assertRaises(Exception):
                AgentClient(f"http://127.0.0.1:{server.server_port}", "bad").call(env)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
