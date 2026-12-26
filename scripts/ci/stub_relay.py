#!/usr/bin/env python3
"""Stub collaboration relay for the T0.7 two-tenant CI gate.

NOT the production relay binary: proves tenant-scoped grant issuance and
verification with a per-instance signing secret. The real two-client scenario
against the real binary remains a release blocker (docs/T0.7_RELEASE_BLOCKERS.md).
"""
import argparse
import hashlib
import hmac
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def make_handler(tenant_id: str, secret: str):
    def sign(payload: bytes) -> str:
        return hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            return

        def _send(self, status, body):
            raw = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == "/health":
                return self._send(200, {"ok": True, "tenant_id": tenant_id, "stub": True})
            if self.path == "/collab":
                grant = self.headers.get("X-HO-Grant", "")
                try:
                    data = json.loads(__import__("base64").urlsafe_b64decode(grant).decode())
                    raw = json.dumps(data["claims"], sort_keys=True, separators=(",", ":")).encode()
                except Exception:
                    return self._send(403, {"error": "invalid_grant"})
                if data.get("tenant_id") != tenant_id or data["claims"].get("tenant_id") != tenant_id:
                    return self._send(403, {"error": "tenant_mismatch"})
                if data["claims"].get("exp", 0) < time.time() or not hmac.compare_digest(sign(raw), data["sig"]):
                    return self._send(403, {"error": "expired_or_bad_signature"})
                return self._send(200, {"ok": True, "tenant_id": tenant_id})
            return self._send(404, {"error": "not_found"})

        def do_POST(self):
            if self.path != "/grant":
                return self._send(404, {"error": "not_found"})
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
            except ValueError:
                return self._send(400, {"error": "bad_json"})
            if body.get("tenant_id") != tenant_id:
                return self._send(403, {"error": "tenant_mismatch"})
            claims = {"tenant_id": tenant_id, "doc": body.get("doc", ""), "exp": int(time.time()) + 300}
            raw = json.dumps(claims, sort_keys=True, separators=(",", ":")).encode()
            import base64
            grant = base64.urlsafe_b64encode(json.dumps({
                "tenant_id": tenant_id, "claims": claims, "sig": sign(raw),
            }).encode()).decode()
            return self._send(200, {"grant": grant, "tenant_id": tenant_id})

    return Handler


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tenant", required=True)
    p.add_argument("--secret", required=True)
    p.add_argument("--port", type=int, required=True)
    args = p.parse_args()
    ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(args.tenant, args.secret)).serve_forever()


if __name__ == "__main__":
    main()
