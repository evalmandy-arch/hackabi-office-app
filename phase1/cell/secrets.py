"""SecretStore protocol and implementations (T1.2).

Refs are opaque pointers of the form ``secret://<backend>/<path>#<version>``.
Registry records and job journals hold refs only, never secret values.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Protocol

REF_RE = re.compile(r"^secret://(?P<backend>[a-z0-9_-]+)/(?P<path>[A-Za-z0-9_./-]+)#(?P<version>[0-9]+)$")


class SecretStore(Protocol):
    def put(self, path: str, value: str) -> str: ...
    def get(self, ref: str) -> str: ...
    def rotate(self, ref: str, value: str) -> str: ...
    def delete(self, ref: str) -> None: ...


def make_ref(backend: str, path: str, version: int) -> str:
    return f"secret://{backend}/{path}#{version}"


def parse_ref(ref: str) -> tuple[str, str, int]:
    m = REF_RE.match(ref)
    if not m:
        raise ValueError(f"invalid secret ref: {ref!r}")
    return m.group("backend"), m.group("path"), int(m.group("version"))


class MemorySecretStore:
    """In-process store for tests and the walking skeleton."""

    backend = "memory"

    def __init__(self) -> None:
        self._data: dict[tuple[str, int], str] = {}
        self._versions: dict[str, int] = {}

    def put(self, path: str, value: str) -> str:
        version = self._versions.get(path, 0) + 1
        self._versions[path] = version
        self._data[(path, version)] = value
        return make_ref(self.backend, path, version)

    def get(self, ref: str) -> str:
        backend, path, version = parse_ref(ref)
        if backend != self.backend:
            raise ValueError(f"ref belongs to backend {backend}")
        return self._data[(path, version)]

    def rotate(self, ref: str, value: str) -> str:
        _, path, _ = parse_ref(ref)
        return self.put(path, value)

    def delete(self, ref: str) -> None:
        backend, path, version = parse_ref(ref)
        if backend != self.backend:
            raise ValueError(f"ref belongs to backend {backend}")
        self._data.pop((path, version), None)


class FileSecretStore:
    """Dev-only JSON file store (0600). Refuses to run when ENV=production."""

    backend = "file"

    def __init__(self, root: str | os.PathLike[str]) -> None:
        if os.environ.get("ENV", "").lower() == "production":
            raise RuntimeError("FileSecretStore is forbidden in production; use VaultSecretStore")
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)

    def _file(self, path: str, version: int) -> Path:
        safe = path.replace("/", "__")
        return self.root / f"{safe}.v{version}.json"

    def put(self, path: str, value: str) -> str:
        existing = list(self.root.glob(path.replace("/", "__") + ".v*.json"))
        version = max((int(p.stem.rsplit(".v", 1)[1]) for p in existing), default=0) + 1
        target = self._file(path, version)
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"path": path, "version": version, "value": value}, fh)
        os.chmod(target, 0o600)
        return make_ref(self.backend, path, version)

    def get(self, ref: str) -> str:
        backend, path, version = parse_ref(ref)
        if backend != self.backend:
            raise ValueError(f"ref belongs to backend {backend}")
        return json.loads(self._file(path, version).read_text(encoding="utf-8"))["value"]

    def rotate(self, ref: str, value: str) -> str:
        _, path, _ = parse_ref(ref)
        return self.put(path, value)

    def delete(self, ref: str) -> None:
        backend, path, version = parse_ref(ref)
        if backend != self.backend:
            raise ValueError(f"ref belongs to backend {backend}")
        self._file(path, version).unlink(missing_ok=True)


class VaultSecretStore:
    """Vault / OpenBao KV v2 store; token from VAULT_TOKEN."""

    backend = "vault"

    def __init__(self, url: str, token: str | None = None, mount: str = "secret") -> None:
        self.url = url.rstrip("/")
        self.token = token or os.environ.get("VAULT_TOKEN", "")
        self.mount = mount
        if not self.token and os.environ.get("VAULT_ROLE_ID") and os.environ.get("VAULT_SECRET_ID"):
            self.login_approle(os.environ["VAULT_ROLE_ID"], os.environ["VAULT_SECRET_ID"])
        if not self.token:
            raise RuntimeError("VAULT_TOKEN or AppRole credentials are required")

    def _request(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            f"{self.url}/v1/{path}",
            data=data,
            method=method,
            headers={"X-Vault-Token": self.token, "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.loads(resp.read().decode()) if resp.status != 204 else {}
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"vault {method} {path}: HTTP {exc.code}") from exc

    def login_approle(self, role_id: str, secret_id: str) -> None:
        resp = self._request("POST", "auth/approle/login", {"role_id": role_id, "secret_id": secret_id})
        self.token = resp["auth"]["client_token"]

    def _data_path(self, path: str) -> str:
        return f"{self.mount}/data/{path}"

    def put(self, path: str, value: str) -> str:
        meta = self._request("GET", f"{self.mount}/metadata/{path}")
        version = int(meta.get("data", {}).get("current_version", 0)) + 1
        self._request("POST", self._data_path(path), {"data": {"value": value}})
        return make_ref(self.backend, path, version)

    def get(self, ref: str) -> str:
        backend, path, version = parse_ref(ref)
        if backend != self.backend:
            raise ValueError(f"ref belongs to backend {backend}")
        payload = {"version": version} if version else {}
        suffix = "?" + urllib.parse.urlencode(payload) if payload else ""
        resp = self._request("GET", self._data_path(path) + suffix)
        return resp["data"]["data"]["value"]

    def rotate(self, ref: str, value: str) -> str:
        _, path, _ = parse_ref(ref)
        return self.put(path, value)

    def delete(self, ref: str) -> None:
        _, path, _ = parse_ref(ref)
        self._request("DELETE", f"{self.mount}/metadata/{path}")
