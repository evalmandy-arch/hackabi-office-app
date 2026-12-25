"""T2.1/T2.2 domain verification, TLS and header-spoofing tests."""
import unittest

from phase1.cell.fake import FakeCellAgent
from phase1.control.api import ControlAPI
from phase1.control.domains import DomainRouter, DomainVerifier
from phase1.control.registry import APIError, Registry


def noop_runner(job, tenant, registry):
    return []


class DomainTests(unittest.TestCase):
    def setUp(self):
        self.registry = Registry(":memory:")
        self.agent = FakeCellAgent()
        self.router = DomainRouter(self.registry, self.agent)
        self.verifier = DomainVerifier(self.registry, dns_lookup=lambda name: self.dns.get(name, []))
        self.dns = {}
        self.api = ControlAPI(self.registry, runner=noop_runner)
        _, payload = self.api.handle("POST", "/api/v1/tenants", {
            "company_name": "Acme", "admin_email": "admin@acme.test", "instance": "acme.test"})
        self.tenant = payload["tenant"]["id"]
        dom = self.registry.add_domain(self.tenant, "www.acme.test")
        self.dns["_ho-verify.www.acme.test"] = [f"ho-verify={dom['verification_token']}"]

    def test_dns_verify_tls_and_routing(self):
        verified = self.verifier.verify(self.tenant, "www.acme.test")
        self.assertEqual(verified["verification_status"], "verified")
        self.registry.set_primary_domain(self.tenant, "www.acme.test")
        challenge = self.verifier.http01_challenge("www.acme.test")
        self.assertIn("/.well-known/acme-challenge/", challenge["url"])
        issued = self.verifier.issue_tls("www.acme.test", acme_ok=True)
        self.assertEqual(issued["tls_status"], "issued")
        resolved = self.router.upsert_route("www.acme.test")
        self.assertEqual(resolved["tenant"], self.tenant)
        self.assertEqual(self.agent.state["routing"]["www.acme.test"], f"{self.tenant}.internal")

    def test_header_spoofing_cannot_switch_tenant(self):
        self.verifier.verify(self.tenant, "www.acme.test")
        self.registry.set_primary_domain(self.tenant, "www.acme.test")
        spoofed = {
            "X-Frappe-Site-Name": "other.internal",
            "X-Forwarded-Host": "other.example",
            "X-Original-Host": "other.example",
            "X-Tenant-ID": "t_000000000000",
        }
        resolved = self.router.resolve("www.acme.test", spoofed)
        self.assertEqual(resolved["tenant"], self.tenant)
        with self.assertRaises(APIError) as ctx:
            self.router.resolve("other.example", spoofed)
        self.assertEqual(ctx.exception.code, "not_found")
        self.assertEqual(self.agent.state["routing"], {})


if __name__ == "__main__":
    unittest.main()
