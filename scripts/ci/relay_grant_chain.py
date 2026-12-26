#!/usr/bin/env python3
"""Chain test: grant from ho_tenant.collab.issue_grant accepted by the real relay.

Runs in CI at arm64 with real Ed25519 keys, the actual ho_tenant issuer and the
opendoc-relay binary built from pin + 37 patches. Proves the full issuer ->
binary chain (write grant orders a frame, read grant cannot write).
"""
from __future__ import annotations

import base64
import json
import os
import socket
import subprocess
import sys
import time
import types
from pathlib import Path
from types import SimpleNamespace

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parent))
from relay_two_client import WS, join_frame, recv_until, submit_frame  # noqa: E402


def b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def main() -> int:
    binary = sys.argv[1]
    work = Path(sys.argv[2])
    repo = Path(__file__).resolve().parent.parent.parent
    work.mkdir(parents=True, exist_ok=True)

    private = Ed25519PrivateKey.generate()
    der = private.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
    kid = "k1"
    conf = {
        "tenant_id": "t_07aaaaaaaaaa",
        "collab_signing_keys": json.dumps({kid: b64u(der)}),
        "collab_signing_kid": kid,
        "collab_prefix": "/collab",
    }
    doc_holder = {"checks": []}

    class Doc:
        def check_permission(self, permission):
            doc_holder["checks"].append(permission)

    frappe = types.ModuleType("frappe")
    frappe.conf = conf
    frappe.session = SimpleNamespace(user="ada@example.com")
    frappe.utils = SimpleNamespace(get_url=lambda: "https://tenant-a.test")
    frappe.ValidationError = type("ValidationError", (Exception,), {})
    frappe.PermissionError = type("PermissionError", (Exception,), {})
    frappe.throw = lambda msg, exc=None: (_ for _ in ()).throw((exc or Exception)(msg))
    frappe.db = SimpleNamespace(get_single_value=lambda *a: None, get_value=lambda *a: "Ada Lovelace")
    frappe.whitelist = lambda *a, **k: (lambda fn: fn)
    frappe.get_doc = lambda doctype, name: Doc()
    sys.modules["frappe"] = frappe
    sys.path.insert(0, str(repo / "server" / "ho_tenant"))
    from ho_tenant import collab

    write_jwt = collab.issue_grant("File", "doc-1", "write")
    read_jwt = collab.issue_grant("File", "doc-1", "read")
    claims = json.loads(base64.urlsafe_b64decode(write_jwt.split(".")[1] + "=="))
    audience = claims["aud"]
    sub = claims["sub"]
    raw_pub = b64u(private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))
    print(f"issued grant: sub={sub} aud={audience} role={claims['role']} kid={claims['kid']}")

    journal = work / "tenants" / conf["tenant_id"] / "collab" / "chain.journal"
    journal.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([binary, "create", str(journal)], check=True, capture_output=True)
    port = 19090
    proc = subprocess.Popen(
        [binary, "serve", str(journal), f"127.0.0.1:{port}", "granted", raw_pub, audience],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    try:
        for _ in range(50):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("relay did not start")

        writer = WS(port)
        writer.send_frame(join_frame(sub, write_jwt))
        welcome = recv_until(writer, "Welcome")
        assert "Welcome" in welcome
        print("PASS\tissuer write grant accepted by real relay\t" + str(welcome.get("Welcome", {}).get("capabilities")))
        writer.send_frame(submit_frame(welcome["Welcome"]["client"], 1, 0))
        ack = recv_until(writer, "Ack")
        assert "Ack" in ack
        print("PASS\twrite grant ordered a binary frame\t" + str(ack))
        writer.close()

        reader = WS(port)
        reader.send_frame(join_frame(sub, read_jwt))
        rwelcome = recv_until(reader, "Welcome")
        reader.send_frame(submit_frame(rwelcome["Welcome"]["client"], 1, 1))
        refused = recv_until(reader, "Refused")
        assert refused["Refused"].get("reason") == "ReadOnlyAccess", refused
        print("PASS\tissuer read grant refused write\t" + str(refused))
        reader.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        if proc.stdout:
            out = proc.stdout.read()
            if out.strip():
                print("== relay output ==\n" + out[-1500:])
    print("grant chain: 3 checks, all PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
