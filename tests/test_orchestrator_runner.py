"""Durable orchestration runner over the signed HTTPS cell-agent contract."""
import threading
import unittest

from phase1.cell.agent import CellAgent, serve as serve_agent
from phase1.cell.fake import FakeCellAgent
from phase1.cell.protocol import AgentClient
from phase1.control.api import ControlAPI
from phase1.control.registry import Registry
from phase1.orchestrator.pipeline import pipeline_steps
from phase1.orchestrator.runner import provision_runner
from phase1.orchestrator.steps import Journal, StepContext, completed_from_rows, run_pipeline


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.backend = FakeCellAgent()
        self.secret = "runner-test-secret"
        self.agent_server = serve_agent(CellAgent(self.secret, self.backend), "127.0.0.1", 0)
        self.thread = threading.Thread(target=self.agent_server.serve_forever, daemon=True)
        self.thread.start()
        self.client = AgentClient(
            f"http://127.0.0.1:{self.agent_server.server_port}", self.secret, cell_id="cell-0"
        )
        self.registry = Registry(":memory:")
        self.runner = provision_runner({"cell-0": self.client})
        self.api = ControlAPI(self.registry, runner=self.runner)

    def tearDown(self):
        self.agent_server.shutdown()
        self.agent_server.server_close()

    def _add(self, instance="acme.test"):
        return self.api.handle("POST", "/api/v1/tenants", {
            "company_name": "Acme", "admin_email": f"admin@{instance}", "instance": instance,
        })

    def test_tenant_provision_persists_steps_and_state_over_signed_http(self):
        status, payload = self._add()
        self.assertEqual(status, 201, payload)
        tenant = payload["tenant"]
        job = payload["job"]
        self.assertEqual(job["status"], "completed")
        self.assertEqual(tenant["status"], "active")
        # Every pipeline step has a persisted journal row for the job.
        db_job = self.registry.get_job(job["id"])
        completed_names = {r["name"] for r in db_job["steps"] if r["status"] == "completed"}
        self.assertEqual(completed_names, {s.name for s in pipeline_steps()})
        self.assertEqual(len(db_job["steps"]), len(pipeline_steps()))
        self.assertRegex(tenant["tenant_id"], r"^t_[a-z0-9]{12}$")
        site = f"{tenant['tenant_id']}.internal"
        self.assertEqual(self.backend.state["routing"], {"acme.test": site})
        cfg = self.backend.state["sites"][site]["config"]
        self.assertEqual(cfg["tenant_status"], "active")
        self.assertNotIn("mail", cfg["enabled_apps"])
        self.assertEqual(tenant["deployments"][0]["status"], "active")
        self.assertEqual(tenant["service_allocations"][0]["service"], "cell")

    def test_failed_job_records_rollback_rows_and_leaves_site_removed(self):
        self.backend.fail_next["smoke.run"] = "simulated smoke outage"
        status, payload = self._add("broken.test")
        self.assertEqual(status, 409, payload)
        self.assertEqual(payload["error"]["code"], "job_failed")
        self.assertEqual(payload["job"]["status"], "failed")
        steps = self.registry.get_job(payload["job"]["id"])["steps"]
        phases = {(r["name"], r["phase"]) for r in steps}
        self.assertIn(("smoke_test", "failed"), phases)
        self.assertIn(("configure_routing", "rollback"), phases)
        self.assertIn(("create_site", "rollback"), phases)
        self.assertEqual(self.backend.state["routing"], {})
        tid = payload["job"]["tenant"]
        self.assertEqual(self.registry.get_tenant(tid)["status"], "draft")

    def test_retry_same_job_starts_fresh_after_rollback(self):
        self.backend.fail_next["smoke.run"] = "transient"
        tenant = self.registry.create_tenant(company_name="Acme", admin_email="admin@acme.test")
        self.registry.add_domain(tenant["id"], "acme.test")
        job = self.registry.create_job(tenant["id"], "provision")
        with self.assertRaises(Exception):
            self.runner(job, tenant, self.registry)
        # A row with phase=rollback invalidates resume state.
        rows = self.registry.get_job(job["id"])["steps"]
        self.assertEqual(completed_from_rows(rows), {})
        # Same job retried now succeeds and records all steps again.
        retry_job = self.registry.create_job(tenant["id"], "deploy")
        rows2 = self.runner(retry_job, tenant, self.registry)
        self.assertTrue(rows2)
        self.assertEqual(self.registry.get_tenant(tenant["id"])["status"], "active")

    def test_missing_cell_agent_is_agent_unavailable(self):
        api = ControlAPI(Registry(":memory:"), runner=provision_runner({}))
        status, payload = api.handle("POST", "/api/v1/tenants", {
            "company_name": "Acme", "admin_email": "admin@acme.test", "instance": "acme.test",
        })
        self.assertEqual(status, 503)
        self.assertEqual(payload["error"]["code"], "agent_unavailable")

    def test_journal_sink_receives_rows_immediately(self):
        seen = []
        agent = FakeCellAgent()
        ctx = StepContext("t_acme00000001", "cell-0", agent,
                          params={"instance": "acme.test", "domains": ["acme.test"]})
        journal = Journal(sink=seen.append)
        rows = run_pipeline(pipeline_steps(), ctx, journal)
        self.assertEqual(len(seen), len(rows))
        self.assertEqual({r["name"] for r in seen}, {s.name for s in pipeline_steps()})


if __name__ == "__main__":
    unittest.main()
