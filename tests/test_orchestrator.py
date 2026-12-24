import unittest

from phase1.orchestrator.pipeline import LAUNCH_APPS, pipeline_steps, tenant_id_for
from phase1.orchestrator.steps import Journal, StepContext, StepFailure, run_pipeline


class DummyAgent:
    def __init__(self, fail_op=None):
        self.ops = []
        self.sites = {}
        self.routes = {}
        self.fail_op = fail_op
        self.failures_left = 1

    def call(self, env):
        op = env.operation
        key = env.idempotency_key
        if key and any(o["idempotency_key"] == key for o in self.ops):
            return {"ok": True, "result": {}, "error": None}
        if op == self.fail_op and self.failures_left:
            self.failures_left -= 1
            return {"ok": False, "result": None, "error": {"code": "agent_unavailable", "message": "transient"}}
        self.ops.append(env.to_dict())
        p = env.params
        site = p.get("site_name", "")
        if op == "site.status":
            info = self.sites.get(site)
            return {"ok": True, "result": {"running": bool(info), "version": "16.64.0" if info else None}, "error": None}
        if op == "site.create":
            self.sites[site] = {"config": {}, "apps": []}
        elif op == "site.install_apps":
            self.sites[site]["apps"] = sorted(set(self.sites[site]["apps"]) | set(p["apps"]))
        elif op == "site.apply_runtime_config":
            self.sites[site]["config"].update(p["config"])
        elif op == "site.set_config":
            self.sites[site]["config"][p["key"]] = p["value"]
        elif op == "site.drop":
            self.sites.pop(site, None)
        elif op == "routing.upsert":
            self.routes[p["hostname"]] = p["upstream"]
        elif op == "routing.remove":
            self.routes.pop(p["hostname"], None)
        elif op == "smoke.run":
            return {"ok": True, "result": {"checks": [{"name": "ping", "ok": True}]}, "error": None}
        return {"ok": True, "result": {}, "error": None}


class OrchestratorTests(unittest.TestCase):
    def test_pipeline_end_to_end_and_resume(self):
        agent = DummyAgent()
        ctx = StepContext("t_" + tenant_id_for("acme.test")[2:12].replace("-", "a"), "cell-0", agent,
                          params={"instance": "acme.test", "admin_email": "admin@acme.test", "domains": ["acme.test"]})
        journal = Journal()
        rows = run_pipeline(pipeline_steps(), ctx, journal)
        self.assertEqual(len(rows), 8)
        self.assertEqual(agent.sites[ctx.params["site_name"]]["config"]["tenant_status"], "active")
        self.assertEqual(agent.routes, {"acme.test": ctx.params["site_name"]})
        self.assertNotIn("mail", ctx.params["enabled_apps"])
        count = len(agent.ops)
        # Resume with a pre-completed journal: no new operations are issued.
        run_pipeline(pipeline_steps(), ctx, Journal())
        self.assertEqual(len(agent.ops), count)

    def test_retry_on_retryable_failure(self):
        agent = DummyAgent(fail_op="site.create")
        tid = "t_" + __import__("hashlib").sha256(b"acme.test").hexdigest()[:12]
        ctx = StepContext(tid, "cell-0", agent, params={"instance": "acme.test", "domains": ["acme.test"]})
        rows = run_pipeline(pipeline_steps(), ctx, Journal(), max_retries=3, backoff=0)
        self.assertEqual(len(ctx.journal), 8)
        self.assertTrue(ctx.params["site_name"] in agent.sites)

    def test_rollback_on_terminal_failure(self):
        agent = DummyAgent(fail_op="smoke.run")
        agent.failures_left = 99
        tid = "t_" + __import__("hashlib").sha256(b"acme.test").hexdigest()[:12]
        ctx = StepContext(tid, "cell-0", agent, params={"instance": "acme.test", "domains": ["acme.test"]})
        with self.assertRaises(StepFailure) as caught:
            run_pipeline(pipeline_steps(), ctx, Journal(), max_retries=1)
        self.assertEqual(caught.exception.code, "apply_failed")
        self.assertEqual(agent.routes, {})
        self.assertEqual(agent.sites, {})


if __name__ == "__main__":
    unittest.main()
