#!/usr/bin/env python3
"""Live two-client relay check with real grants issued by office.internal.

Extracts the Ed25519 public key from ho_tenant.collab.public_keys and mints
write/read grants with ho_tenant.collab.issue_grant on the live site, then
drives two binary WebSocket clients against the deployed opendoc-relay binary.
"""
from __future__ import annotations

import base64
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

from cryptography.hazmat.primitives import serialization

sys.path.insert(0, str(Path(__file__).resolve().parent))
from relay_two_client import WS, recv_until, submit_frame  # noqa: E402

BENCH = "docker exec home-office-office-backend-1 bench --site office.internal execute"


def bench_exec(method: str, args=None) -> str:
    cmd = [
        "docker", "exec", "home-office-office-backend-1",
        "bench", "--site", "office.internal", "execute", method,
    ]
    if args is not None:
        cmd += ["--args", json.dumps(args)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"bench exec {method} failed rc={proc.returncode}: "
            f"{proc.stderr[-1200:] or proc.stdout[-1200:]}")
    out = proc.stdout.strip()
    # bench prints a JSON-quoted string; decode once or twice.
    try:
        val = json.loads(out)
        return json.loads(val) if isinstance(val, str) and val.startswith('"') else val
    except ValueError:
        return out


def raw_pub(spki_b64url: str) -> str:
    spki = base64.urlsafe_b64decode(spki_b64url + "==")
    key = serialization.load_der_public_key(spki)
    return base64.urlsafe_b64encode(key.public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)).rstrip(b"=").decode()


def main() -> int:
    binary = sys.argv[1]
    doc = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else "V010-VERIFY"
    keys = bench_exec("ho_tenant.collab.public_keys")
    kid, spki = next(iter(next(iter(keys.values())).items()))
    pub = raw_pub(spki)
    write_jwt = bench_exec("ho_tenant.collab.issue_grant", ["File", doc, "write"])
    read_jwt = bench_exec("ho_tenant.collab.issue_grant", ["File", doc, "read"])
    claims = json.loads(base64.urlsafe_b64decode(write_jwt.split(".")[1] + "=="))
    aud, sub = claims["aud"], claims["sub"]
    print(f"live grant: sub={sub} aud={aud} kid={kid}")
    journal = Path("/tmp/live-relay-check/r1.journal")
    journal.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([binary, "create", str(journal)], check=True, capture_output=True)
    port = 19091
    proc = subprocess.Popen([binary, "serve", str(journal), f"127.0.0.1:{port}", "granted", pub, aud],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        for _ in range(50):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("relay did not start")
        a = WS(port)
        a.send_frame({"Join": {"protocol": 7, "identity": sub,
                               "grant": list(write_jwt.encode()), "resume": None}})
        wa = recv_until(a, "Welcome")
        a.send_frame(submit_frame(wa["Welcome"]["client"], 1, 0))
        ack = recv_until(a, "Ack")
        assert "Ack" in ack
        print("PASS\tlive write grant ordered a binary frame")
        b = WS(port)
        b.send_frame({"Join": {"protocol": 7, "identity": sub,
                               "grant": list(read_jwt.encode()), "resume": None}})
        wb = recv_until(b, "Welcome")
        b.send_frame(submit_frame(wb["Welcome"]["client"], 1, 1))
        refused = recv_until(b, "Refused")
        assert refused["Refused"].get("reason") == "ReadOnlyAccess", refused
        print("PASS\tlive read grant refused write")
        a.close(); b.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
