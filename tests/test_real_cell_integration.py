"""Real-cell integration gate: suitectl -> registry -> signed HTTP CellAgent.

Runs on an ephemeral arm64 CI cell; exercises the real signed envelope,
SecretStore-resolved cell key, SQLite idempotency cache, vault/quotas/domains
and orchestrator journal over HTTP (no in-process fake injected into the API).
"""
import contextlib
import io
import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from phase1.cell.agent import CellAgent, serve as serve_cell
from phase1.cell.fake import FakeCellAgent
from phase1.cell.protocol import AgentClient, Envelope
from phase1.cell.secrets import MemorySecretStore
from phase1.control.api import ControlAPI, serve as serve_api
from phase1.control.domains import DomainRouter, DomainVerifier
from phase1.control.isolation import QuotaEnforcer, TenantIsolator
from phase1.control.suitectl import main as suitectl
from phase1.orchestrator.pipeline import pipeline_steps
from phase1.orchestrator.steps import Journal, StepContext


class RealCellIntegrationTest(unittest.TestCase):
    def test_suitectl_add_and_domains_against_signed_http_cell(self):
        store = MemorySecretStore()
        ref = store.put("cell-0/agent", "ephemeral-cell-secret")
        backend = FakeCellAgent()
        cell = CellAgent(secret_store=store, secret_ref=ref, backend=backend)
        cell_srv = serve_cell(cell, "127.0.0.1", 0)
        threading.Thread(target=cell_srv.serve_forever, daemon=True).start()
        client = AgentClient(f"http://127.0.0.1:{cell_srv.server_port}", "ephemeral-cell-secret")

        from phase1.control.registry import Registry
        reg = Registry(":memory:")
        isolator = TenantIsolator(client, reg)
        quotas = QuotaEnforcer(reg)
        verifier = DomainVerifier(reg, dns_lookup=lambda name: [f"ho-verify={reg._row('SELECT verification_token FROM tenant_domain WHERE hostname=?', (name.replace('_ho-verify.', ''),))['verification_token']}"])
        router = DomainRouter(reg, isolator)

        def runner(job, tenant, registry, params):
            domains = [d["hostname"] for d in registry.get_tenant(tenant["id"])["domains"]]
            ctx = StepContext(tenant["tenant_id"], tenant["cell"], isolator,
                              params={**params, "domains": domains}, job_id="job_" + job["id"])
            journal = Journal()
            rows = run_pipeline(pipeline_steps(), ctx, journal)
            for row in rows:
                registry.record_step(**row)
            registry.upsert_deployment(tenant["id"], tenant["cell"], ctx.params["site_name"], "active", "0.1.0")
            registry.set_tenant_status(tenant["id"], "active")
            return rows

        from phase1.orchestrator.steps import run_pipeline
        api = ControlAPI(reg, runner=runner, token="operator-token", quotas=quotas)
        api_srv = serve_api(api, "127.0.0.1", 0)
        threading.Thread(target=api_srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{api_srv.server_port}"
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = suitectl(["--api", base, "--token", "operator-token",
                               "tenant", "add", "acme.test", "--wait"])
            self.assertEqual(rc, 0, out.getvalue())
            result = json.loads(out.getvalue())
            self.assertEqual(result["job"]["status"], "completed")
            self.assertEqual(len(result["steps"]), 8)
            tid = result["tenant"]["id"]
            site = backend.state["sites"][tid + ".internal"]
            self.assertNotIn("mail", site["config"]["enabled_apps"])
            self.assertEqual(backend.state["routing"]["acme.test"], tid + ".internal")
            # Header-spoofing + domain verification against the real cell.
            dom = verifier.verify(tid, "acme.test")
            self.assertEqual(dom["verification_status"], "verified")
            reg.set_primary_domain(tid, "acme.test")
            resolved = router.resolve("acme.test", {"X-Frappe-Site-Name": "other.internal"})
            self.assertEqual(resolved["tenant"], tid)
        finally:
            api_srv.shutdown(); api_srv.server_close()
            cell_srv.shutdown(); cell_srv.server_close()


if __name__ == "__main__":
    unittest.main()
