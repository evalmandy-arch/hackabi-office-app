#!/usr/bin/env python3
"""Real two-client scenario and grant-contract measurement against opendoc-relay.

Runs in CI on arm64 against the binary built from pinned CasualOffice/opendoc
plus the repository's patch series. No external Python dependencies beyond
`cryptography` (raw RFC 6455 WebSocket + ODC1 binary frame codec implemented
here). All checks are reported as PASS/FAIL lines and a JSON summary.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import struct
import subprocess
import sys
import time
import uuid
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

PROTOCOL_VERSION = 7
FRAME_MAGIC = b"ODC1"
FRAME_VERSION = 1
ENCODING_JSON = 1
AUD = "wss://tenant-a.test/collab/rooms/r1"
TENANT_A = "t_07aaaaaaaaaa"
TENANT_B = "t_07bbbbbbbbbb"
RESULTS: list[dict] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append({"name": name, "ok": bool(ok), "detail": detail})
    print(f"{'PASS' if ok else 'FAIL'}\t{name}\t{detail}")
    if not ok:
        sys.exit(1)


def recv_until(ws: WS, key: str, timeout: float = 10.0) -> dict:
    """Read frames until the expected server message type arrives."""
    deadline = time.time() + timeout
    seen = []
    while time.time() < deadline:
        msg = ws.recv_frame(max(0.2, deadline - time.time()))
        print(f"  frame: {str(msg)[:240]}")
        if key in msg:
            return msg
        seen.append(msg)
    raise AssertionError(f"no {key} frame; saw {seen}")


def b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def frame(payload: dict) -> bytes:
    body = json.dumps(payload, separators=(",", ":")).encode()
    return FRAME_MAGIC + struct.pack("<HHI", FRAME_VERSION, ENCODING_JSON, len(body)) + body


def decode_frames(data: bytes) -> list[dict]:
    out = []
    while len(data) >= 12:
        assert data[:4] == FRAME_MAGIC, f"bad magic: {data[:4]!r}"
        ver, enc, length = struct.unpack_from("<HHI", data, 4)
        assert ver == FRAME_VERSION and enc == ENCODING_JSON
        if len(data) < 12 + length:
            break
        out.append(json.loads(data[12:12 + length]))
        data = data[12 + length:]
    return out


class WS:
    def __init__(self, port: int) -> None:
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        key = b64u(os.urandom(16))
        req = (
            f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode())
        header = b""
        while b"\r\n\r\n" not in header:
            header += self.sock.recv(4096)
        assert b"101 " in header.split(b"\r\n")[0], header[:200]
        self.buf = header.split(b"\r\n\r\n", 1)[1]

    def send_frame(self, payload: dict) -> None:
        data = frame(payload)
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        length = len(data)
        hdr = bytes([0x82])
        if length < 126:
            hdr += bytes([0x80 | length])
        elif length < 65536:
            hdr += bytes([0x80 | 126]) + struct.pack(">H", length)
        else:
            hdr += bytes([0x80 | 127]) + struct.pack(">Q", length)
        self.sock.sendall(hdr + mask + masked)

    def _read(self, n: int) -> bytes:
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise EOFError("socket closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def recv_frame(self, timeout: float = 5.0) -> dict:
        self.sock.settimeout(timeout)
        first, second = self._read(2)
        op = first & 0x0F
        masked = second & 0x80
        length = second & 0x7F
        if length == 126:
            length = struct.unpack(">H", self._read(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", self._read(8))[0]
        mask = self._read(4) if masked else None
        data = self._read(length)
        if mask:
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        if op == 0x8:
            raise EOFError("close frame")
        if op != 0x2:
            raise RuntimeError(f"expected binary frame, got opcode {op}")
        decoded = decode_frames(data)
        assert len(decoded) == 1, decoded
        return decoded[0]

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


def jwt(secret: Ed25519PrivateKey, claims: dict, *, alg: str = "EdDSA") -> str:
    header = b64u(json.dumps({"alg": alg, "typ": "JWT"}, separators=(",", ":")).encode())
    payload = b64u(json.dumps(claims, separators=(",", ":")).encode())
    signed = f"{header}.{payload}".encode()
    sig = secret.sign(signed)
    return f"{header}.{payload}.{b64u(sig)}"


def join_frame(identity: str, token: str | list[int] | None) -> dict:
    return {"Join": {
        "protocol": PROTOCOL_VERSION,
        "identity": identity,
        "grant": list(token.encode()) if isinstance(token, str) else token,
        "resume": None,
    }}


MINIMAL_OP = {
    "operation": {"InsertText": {"at": {"node": "0" * 30 + "11", "offset": 4}, "text": "hi"}},
    "mint": "00000000000000220000000000000400",
    "intent": {"anchor": None, "affinity": "After"},
    "introduces": [],
}


def submit_frame(client: int, seq: int, base=0) -> dict:
    # Base is an externally tagged enum: {"Revision": u64} or "Chained".
    # A non-empty WireOperation is required (Session::commit refuses empty chunks).
    return {"Submit": {"client": client, "seq": seq,
                       "base": {"Revision": base} if isinstance(base, int) else base,
                       "operations": [MINIMAL_OP]}}


def main() -> int:
    binary = sys.argv[1]
    work = Path(sys.argv[2])
    work.mkdir(parents=True, exist_ok=True)
    tenant_dir = work / "tenants" / TENANT_A / "collab"
    tenant_dir.mkdir(parents=True, exist_ok=True)
    journal = tenant_dir / "r1.journal"
    subprocess.run([binary, "create", str(journal)], check=True, capture_output=True)

    key_a = Ed25519PrivateKey.generate()
    key_b = Ed25519PrivateKey.generate()
    pub_a = b64u(key_a.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
    pub_b = b64u(key_b.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
    now = int(time.time())

    def grant(secret=key_a, *, sub="alice", role="editor", aud=AUD, exp=None, nbf=None, alg="EdDSA"):
        claims = {"sub": sub, "aud": aud, "exp": exp or now + 600,
                  "role": role, "name": sub, "iat": now, "jti": uuid.uuid4().hex}
        if nbf is not None:
            claims["nbf"] = nbf
        return jwt(secret, claims, alg=alg)

    port = 19080
    proc = subprocess.Popen(
        [binary, "serve", str(journal), f"127.0.0.1:{port}", "granted", pub_a, AUD],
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

        tok_a = grant(sub="alice", role="editor")
        tok_b = grant(sub="bob", role="editor")
        a = WS(port)
        b = WS(port)
        a.send_frame(join_frame("alice", tok_a))
        welcome_a = recv_until(a, "Welcome")
        b.send_frame(join_frame("bob", tok_b))
        welcome_b = recv_until(b, "Welcome")
        check("two granted clients get Welcome", "Welcome" in welcome_a and "Welcome" in welcome_b,
              f"A.client={welcome_a.get('Welcome', {}).get('client')} B.client={welcome_b.get('Welcome', {}).get('client')}")
        client_a = welcome_a["Welcome"]["client"]
        client_b = welcome_b["Welcome"]["client"]

        # Binary frames between two WebSocket clients.
        a.send_frame(submit_frame(client_a, 1))
        ack = recv_until(a, "Ack")
        applied_b = recv_until(b, "Apply")
        check("binary frame ordered and fanned out to second client",
              "Ack" in ack and "Apply" in applied_b,
              f"ack={ack} apply_arrival={applied_b.get('Apply')}")

        b.send_frame(submit_frame(client_b, 1, 1))
        ack_b = recv_until(b, "Ack")
        applied_a = recv_until(a, "Apply")
        check("second client's binary frame reaches first client", "Ack" in ack_b and "Apply" in applied_a,
              f"ack={ack_b}")

        # Read grant cannot write.
        viewer = WS(port)
        tok_viewer = grant(sub="carol", role="viewer")
        viewer.send_frame(join_frame("carol", tok_viewer))
        wv = recv_until(viewer, "Welcome")
        check("viewer gets Welcome", "Welcome" in wv, f"capabilities={wv.get('Welcome', {}).get('capabilities')}")
        viewer.send_frame(submit_frame(wv["Welcome"]["client"], 1))
        refused = recv_until(viewer, "Refused")
        check("read grant cannot write", refused["Refused"].get("reason") == "ReadOnlyAccess", str(refused))

        # Session guard on the live path: forged client id.
        a.send_frame(submit_frame(client_b, 2))
        forged = recv_until(a, "Refused")
        check("session guard refuses forged client id",
              forged["Refused"].get("reason") == "NotAuthorised", str(forged))
        # Session guard: submit before join.
        early = WS(port)
        early.send_frame(submit_frame(1, 1))
        early_refusal = early.recv_frame()
        check("session guard refuses submit before join", "Stopped" in early_refusal or "Refused" in early_refusal,
              str(early_refusal))
        early.close()

        # Grant contract measurements with test tokens.
        cases = [
            ("wrong audience", WS(port), grant(aud="wss://tenant-b.test/collab/rooms/r1")),
            ("expired token", WS(port), grant(exp=now - 120)),
            ("not yet valid", WS(port), grant(nbf=now + 600)),
            ("viewer role accepted on join", WS(port), grant(sub="dave", role="viewer")),
            ("wrong signing key", WS(port), grant(secret=key_b)),
            ("alg none refused", WS(port), grant(alg="none")),
            ("subject mismatch refused", WS(port), tok_a),  # join identity "eve" with alice's token
            ("grantless join refused", WS(port), None),
            ("audience array accepted", WS(port), grant(aud=["other", AUD])),
        ]
        def first_answer(ws: WS, timeout: float = 10.0) -> dict:
            deadline = time.time() + timeout
            while time.time() < deadline:
                msg = ws.recv_frame(max(0.2, deadline - time.time()))
                print(f"  frame: {str(msg)[:240]}")
                if "Welcome" in msg or "Stopped" in msg:
                    return msg
            raise AssertionError("no Welcome/Stopped answer")

        for name, ws, token in cases:
            print(f"case: {name}")
            ident = "eve" if "subject mismatch" in name else "dave"
            ws.send_frame(join_frame(ident, token))
            answer = first_answer(ws)
            expect = "Welcome" if name in ("viewer role accepted on join", "audience array accepted") else "Stopped"
            if expect == "Welcome":
                check(name, "Welcome" in answer, str(answer)[:160])
            else:
                check(name, "Stopped" in answer and answer["Stopped"].get("reason") == "NotAuthorised",
                      str(answer)[:160])
            ws.close()

        # Tenant B refused: audience and key for tenant B cannot enter tenant A's room.
        b_ws = WS(port)
        b_ws.send_frame(join_frame("bob-b", grant(secret=key_b, sub="bob-b", aud="wss://tenant-b.test/collab/r1")))
        b_answer = recv_until(b_ws, "Stopped")
        check("tenant B refused on tenant A relay",
              "Stopped" in b_answer and b_answer["Stopped"].get("reason") == "NotAuthorised", str(b_answer))
        b_ws.close()

        a.close(); b.close(); viewer.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        if proc.stdout:
            out = proc.stdout.read()
            if out.strip():
                print("== relay output ==\n" + out[-2000:])

    # Persistence under tenants/<tid>/collab/ and replay via `inspect`.
    check("journal persisted under tenants/<tid>/collab/", journal.is_file() and journal.stat().st_size > 0,
          f"{journal} ({journal.stat().st_size if journal.exists() else 0} bytes)")
    inspected = subprocess.run([binary, "inspect", str(journal)], check=True, capture_output=True, text=True)
    check("journal replay reports ordered chunks", "ordered entries retained: 2" in inspected.stdout,
          inspected.stdout.strip().replace("\n", " | "))

    Path("relay-scenario-results.json").write_text(json.dumps(RESULTS, indent=2), encoding="utf-8")
    print(f"relay scenario: {len(RESULTS)} checks, all PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
