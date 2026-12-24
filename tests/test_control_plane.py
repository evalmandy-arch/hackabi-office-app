import unittest

from phase1.control.api import ControlAPI
from phase1.control.registry import APIError, Registry


def fake_runner(job, tenant, registry):
    steps = ["reserve_tenant", "create_site", "apply_runtime_config", "activate"]
    for i, name in enumerate(steps):
        registry.record_step(job=job["id"], name=name, phase="apply", status="completed",
                             started_at=i, ended_at=i + 1, detail="ok", data_json="{}")
    registry.upsert_deployment(tenant["id"], tenant["cell"], f"{tenant['tenant_id']}.internal", "active", "0.1.0")
    return registry.get_job(job["id"])["steps"]


class ControlPlaneTests(unittest.TestCase):
    def setUp(self):
        self.api = ControlAPI(Registry(":memory:"), runner=fake_runner)

    def test_create_tenant_and_job(self):
        status, payload = self.api.handle("POST", "/api/v1/tenants", {
            "company_name": "Acme", "admin_email": "admin@acme.test", "instance": "acme.test"})
        self.assertEqual(status, 201)
        tid = payload["tenant"]["tenant_id"]
        self.assertRegex(tid, r"^t_[a-z0-9]{12}$")
        self.assertEqual(payload["job"]["status"], "completed")
        self.assertEqual(len(payload["steps"]), 4)
        self.assertEqual([d["hostname"] for d in payload["tenant"]["domains"]], ["acme.test"])
        status, job = self.api.handle("GET", f"/api/v1/jobs/{payload['job']['id']}")
        self.assertEqual(status, 200)
        self.assertEqual(len(job["job"]["steps"]), 4)

    def test_domain_lifecycle_and_error_taxonomy(self):
        _, payload = self.api.handle("POST", "/api/v1/tenants", {
            "company_name": "Acme", "admin_email": "admin@acme.test", "instance": "acme.test"})
        tid = payload["tenant"]["id"]
        status, err = self.api.handle("POST", f"/api/v1/tenants/{tid}/domains", {"hostname": "acme.test"})
        self.assertEqual(status, 409)
        self.assertEqual(err["error"]["code"], "conflict")
        status, dom = self.api.handle("POST", f"/api/v1/tenants/{tid}/domains", {"hostname": "www.acme.test"})
        self.assertEqual(status, 201)
        status, dns = self.api.handle("GET", f"/api/v1/tenants/{tid}/domains/www.acme.test/dns-records")
        self.assertEqual(status, 200)
        self.assertEqual(dns["records"][0]["type"], "TXT")
        status, _ = self.api.handle("POST", f"/api/v1/tenants/{tid}/domains/www.acme.test/verify")
        self.assertEqual(status, 200)
        status, _ = self.api.handle("POST", f"/api/v1/tenants/{tid}/domains/www.acme.test/primary")
        self.assertEqual(status, 200)
        status, _ = self.api.handle("DELETE", f"/api/v1/tenants/{tid}/domains/www.acme.test")
        self.assertEqual(status, 200)
        status, err = self.api.handle("POST", "/api/v1/tenants/nope/deploy", {})
        self.assertEqual(status, 404)
        self.assertEqual(err["error"]["code"], "not_found")

    def test_auth_and_delete_confirmation(self):
        api = ControlAPI(Registry(":memory:"), runner=fake_runner, token="secret-token")
        status, err = api.handle("POST", "/api/v1/tenants", {"company_name": "Acme", "admin_email": "a@b.test"})
        self.assertEqual(status, 401)
        self.assertEqual(err["error"]["code"], "unauthorized")
        status, payload = api.handle("POST", "/api/v1/tenants",
                                     {"company_name": "Acme", "admin_email": "a@b.test"}, auth_token="secret-token")
        tid = payload["tenant"]["id"]
        status, err = api.handle("DELETE", f"/api/v1/tenants/{tid}", auth_token="secret-token")
        self.assertEqual(status, 422)
        self.assertEqual(err["error"]["code"], "validation_error")
        status, _ = api.handle("DELETE", f"/api/v1/tenants/{tid}?confirm=true", auth_token="secret-token")
        self.assertEqual(status, 200)


if __name__ == "__main__":
    unittest.main()
