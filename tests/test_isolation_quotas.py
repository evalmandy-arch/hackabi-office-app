"""T3.x isolation, quotas and tenant #0 adoption (suitectl tenant adopt)."""
import contextlib
import io
import json
import threading
import unittest
import uuid

from phase1.cell.fake import FakeCellAgent
from phase1.control.api import ControlAPI, serve
from phase1.control.isolation import QuotaEnforcer, TenantIsolator
from phase1.control.registry import APIError, Registry
from phase1.control.suitectl import main as suitectl
from phase1.orchestrator.steps import _Envelope


class IsolationQuotaTests(unittest.TestCase):
    def setUp(self):
        self.registry = Registry(":memory:")
        self.backend = FakeCellAgent()
        self.isolator = TenantIsolator(self.backend, self.registry)
        self.quotas = QuotaEnforcer(self.registry)

    def op(self, tenant_id, operation, params):
        env = _Envelope(uuid.uuid4().hex, tenant_id, operation, params, 0, uuid.uuid4().hex)
        return self.isolator.call(env)

    def test_tenant_isolation(self):
        a = "t_" + "a" * 12
        b = "t_" + "b" * 12
        self.assertEqual(self.op(a, "site.create", {"site_name": f"{a}.internal"})["ok"], True)
        with self.assertRaises(APIError) as ctx:
            self.op(a, "site.set_config", {"site_name": f"{b}.internal", "key": "k", "value": "v"})
        self.assertEqual(ctx.exception.code, "forbidden")
        self.assertEqual(TenantIsolator.collab_path(a), f"tenants/{a}/collab/")

    def test_quotas_and_mail_out_of_scope(self):
        _, payload = ControlAPI(self.registry, runner=lambda *a: []).handle("POST", "/api/v1/tenants", {
            "company_name": "Acme", "admin_email": "admin@acme.test", "instance": "acme.test"})
        tid = payload["tenant"]["id"]
        self.assertEqual(self.quotas.check(tid, "users", 5)["limit"], 25)
        with self.assertRaises(APIError) as ctx:
            self.quotas.check(tid, "mail", 1)
        self.assertEqual(ctx.exception.code, "forbidden")
        with self.assertRaises(APIError):
            self.quotas.check(tid, "users", 26)

    def test_suitectl_tenant_adopt_for_tenant_zero(self):
        # Seeded scratch site representing tenant #0 (legacy name office.internal).
        def adopt_runner(job, tenant, registry, params):
            if job["kind"] != "adopt":
                return []
            self.op(tenant["tenant_id"], "site.adopt",
                    {"site_name": params["site_name"], "reason": params["reason"]})
            registry.upsert_deployment(tenant["id"], tenant["cell"], params["site_name"], "adopted", "0.1.0")
            registry.set_tenant_status(tenant["id"], "active")
            return []

        api = ControlAPI(self.registry, runner=adopt_runner, quotas=self.quotas)
        server = serve(api, "127.0.0.1", 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}"
        try:
            status, payload = api.handle("POST", "/api/v1/tenants", {
                "company_name": "Home Office Zero", "admin_email": "admin@office.internal",
                "instance": "desk.hackabi.com"})
            self.assertEqual(status, 201)
            tid = payload["tenant"]["id"]
            # Bind the legacy site to tenant #0 in the registry before adoption.
            self.registry.upsert_deployment(tid, "cell-0", "office.internal", "seeded", "16.64.0")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = suitectl(["--api", url, "tenant", "adopt", tid, "--site", "office.internal", "--wait"])
            self.assertEqual(rc, 0, out.getvalue())
            result = json.loads(out.getvalue())
            self.assertEqual(result["job"]["status"], "completed")
            self.assertEqual(result["tenant"]["status"], "active")
            ops = [o for o in self.backend.operations if o["operation"] == "site.adopt"]
            self.assertEqual(len(ops), 1)
            self.assertEqual(ops[0]["params"]["site_name"], "office.internal")
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
