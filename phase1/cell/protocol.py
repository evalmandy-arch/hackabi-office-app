"""Signed cell-agent envelope, allowlist and HTTP client (T1.3)."""
from __future__ import annotations

import hashlib
import hmac
import json
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from typing import Any

TIMESTAMP_WINDOW = 300  # seconds

ALLOWED_OPERATIONS = frozenset({
    "site.create", "site.adopt", "site.install_apps", "site.set_config",
    "site.apply_runtime_config", "site.migrate", "site.backup", "site.restore",
    "site.drop", "site.status", "relay.start", "relay.stop", "relay.status",
    "routing.upsert", "routing.remove", "smoke.run",
})


class AgentError(Exception):
    def __init__(self, code: str, message: str, status: int = 502) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass
class Envelope:
    request_id: str
    tenant_id: str
    operation: str
    params: dict[str, Any] = field(default_factory=dict)
    issued_at: int = field(default_factory=lambda: int(time.time()))
    idempotency_key: str = field(default_factory=lambda: str(uuid.uuid4()))

    def to_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "tenant_id": self.tenant_id,
            "operation": self.operation,
            "params": self.params,
            "issued_at": self.issued_at,
            "idempotency_key": self.idempotency_key,
        }


def sign(secret: str, timestamp: str, raw_body: bytes) -> str:
    mac = hmac.new(secret.encode(), f"{timestamp}.".encode() + raw_body, hashlib.sha256)
    return mac.hexdigest()


def canonical_body(env: Envelope) -> bytes:
    return json.dumps(env.to_dict(), sort_keys=True, separators=(",", ":")).encode()


def verify_request(
    secret: str, raw_body: bytes, signature: str | None, timestamp: str | None,
    *, now: int | None = None,
) -> dict[str, Any]:
    if not signature or not timestamp:
        raise AgentError("unauthorized", "missing signature or timestamp", 401)
    try:
        ts = int(timestamp)
    except ValueError as exc:
        raise AgentError("unauthorized", "invalid timestamp", 401) from exc
    current = now if now is not None else int(time.time())
    if abs(current - ts) > TIMESTAMP_WINDOW:
        raise AgentError("unauthorized", "timestamp outside window", 401)
    expected = sign(secret, timestamp, raw_body)
    if not hmac.compare_digest(expected, signature):
        raise AgentError("unauthorized", "bad signature", 401)
    try:
        payload = json.loads(raw_body)
    except ValueError as exc:
        raise AgentError("validation_error", "invalid JSON", 422) from exc
    if not isinstance(payload, dict) or payload.get("operation") not in ALLOWED_OPERATIONS:
        raise AgentError("validation_error", "unknown operation", 422)
    for key in ("request_id", "tenant_id", "issued_at", "idempotency_key"):
        if key not in payload:
            raise AgentError("validation_error", f"missing {key}", 422)
    return payload


class AgentClient:
    """HTTPS client that signs every request with the per-cell secret."""

    def __init__(self, base_url: str, secret: str, cell_id: str = "cell-0") -> None:
        self.base_url = base_url.rstrip("/")
        self.secret = secret
        self.cell_id = cell_id

    def call(self, env: Envelope) -> dict[str, Any]:
        raw = canonical_body(env)
        ts = str(int(time.time()))
        req = urllib.request.Request(
            f"{self.base_url}/operation",
            data=raw,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "X-HO-Signature": sign(self.secret, ts, raw),
                "X-HO-Timestamp": ts,
                "X-HO-Agent": self.cell_id,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                result = json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            body = exc.read().decode()
            try:
                err = json.loads(body).get("error", {})
            except ValueError:
                raise AgentError("agent_error", body or f"HTTP {exc.code}", 502) from exc
            raise AgentError(err.get("code", "agent_error"), err.get("message", "agent failed"), 502) from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise AgentError("agent_unavailable", str(exc), 503) from exc
        if not result.get("ok"):
            err = result.get("error") or {}
            raise AgentError(err.get("code", "agent_error"), err.get("message", "agent failed"))
        return result.get("result") or {}
