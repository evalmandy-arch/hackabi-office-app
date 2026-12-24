"""Walking-skeleton gate: suitectl tenant add end-to-end against FakeCellAgent."""
import contextlib
import io
import json
import os
import tempfile
import threading
import unittest

from phase1.cell.fake import FakeCellAgent
from phase1.cell.secrets import FileSecretStore
from phase1.control.api import ControlAPI, serve
from phase1.control.registry import Registry
from phase1.control.suitectl import main as suitectl
from phase1.orchestrator.pipeline import pipeline_steps
from phase1.orchestrator.steps import Journal, StepContext, run_pipeline


class SkeletonTests(unittest.TestCase):
    def test_suitectl_tenant_add_wait(self):
        backend = FakeCellAgent()
        with tempfile.TemporaryDirectory() as tmp:
            secrets = FileSecretStore(tmp)
            ref = secrets.put("cell-0/agent-secret", "skeleton-secret")

            def runner(job, tenant, registry):
                domains = [d["hostname"] for d in registry.get_tenant(tenant["id"])["domains"]]
                ctx = StepContext(
                    tenant["tenant_id"], tenant["cell"], backend,
                    params={"instance": domains[0], "domains": domains,
                            "admin_email": tenant["admin_email"]},
                    job_id="job_" + job["id"],
                )
                journal = Journal()
                rows = run_pipeline(pipeline_steps(), ctx, journal, max_retries=3)
                for row in rows:
                    registry.record_step(**row)
                registry.upsert_deployment(tenant["id"], tenant["cell"], ctx.params["site_name"],
                                           "active", tenant["release_version"])
                registry.put_service_allocation(tenant["id"], "cell", "cell-0",
                                                config={"site_name": ctx.params["site_name"]},
                                                secret_refs=[ref])
                registry.set_tenant_status(tenant["id"], "active")
                return rows

            api = ControlAPI(Registry(":memory:"), runner=runner)
            server = serve(api, "127.0.0.1", 0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            url = f"http://127.0.0.1:{server.server_port}"
            try:
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    rc = suitectl(["--api", url, "tenant", "add", "acme.test", "--wait",
                                   "--company", "Acme", "--email", "admin@acme.test"])
                self.assertEqual(rc, 0, out.getvalue())
                payload = json.loads(out.getvalue())
                self.assertEqual(payload["job"]["status"], "completed")
                self.assertEqual(len(payload["steps"]), 8)
                self.assertEqual(payload["tenant"]["status"], "active")
                self.assertEqual(backend.state["routing"],
                                 {"acme.test": payload["tenant"]["tenant_id"] + ".internal"})
                site = backend.state["sites"][payload["tenant"]["tenant_id"] + ".internal"]
                self.assertNotIn("mail", site["config"]["enabled_apps"])
                self.assertEqual(site["config"]["tenant_status"], "active")

                # Idempotent re-deploy issues no new mutating operations.
                mutating = lambda ops: [o for o in ops if o["operation"] not in ("site.status", "smoke.run")]
                before = mutating(backend.operations)
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    rc = suitectl(["--api", url, "tenant", "deploy", payload["tenant"]["id"], "--wait"])
                self.assertEqual(rc, 0, out.getvalue())
                self.assertEqual(mutating(backend.operations), before)

                tid = payload["tenant"]["id"]
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(suitectl(["--api", url, "tenant", "status", tid]), 0)
                self.assertEqual(json.loads(out.getvalue())["tenant"]["id"], tid)
                self.assertEqual(suitectl(["--api", url, "tenant", "remove", tid]), 0)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
