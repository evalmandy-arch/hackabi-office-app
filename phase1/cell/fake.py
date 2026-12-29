"""Local in-process cell agent with recorded operations and fault injection."""
from __future__ import annotations

import time
import uuid
from typing import Any, Callable

from .protocol import ALLOWED_OPERATIONS, Envelope


class FakeCellAgent:
    """Implements the same operation contract as the HTTPS cell agent."""

    def __init__(self) -> None:
        self.state: dict[str, Any] = {"sites": {}, "routing": {}, "relays": {}}
        self.operations: list[dict[str, Any]] = []
        self.idempotency: dict[str, dict[str, Any]] = {}
        self._idempotent_envs: dict[str, Envelope] = {}
        self.fail_next: dict[str, str] = {}
        self.delay_seconds: float = 0.0

    def call(self, env: Envelope) -> dict[str, Any]:
        if env.operation not in ALLOWED_OPERATIONS:
            return {"request_id": env.request_id, "ok": False, "result": None,
                    "error": {"code": "validation_error", "message": "unknown operation"}}
        cleanup_ops = {"site.drop", "routing.remove", "relay.stop"}
        if env.operation not in cleanup_ops and env.idempotency_key in self.idempotency:
            return self.idempotency[env.idempotency_key]
        if self.delay_seconds:
            time.sleep(self.delay_seconds)
        failure = self.fail_next.pop(env.operation, None)
        if failure:
            return {"request_id": env.request_id, "ok": False, "result": None,
                    "error": {"code": "agent_error", "message": failure}}
        self.operations.append(env.to_dict())
        result = self._dispatch(env)
        response = {"request_id": env.request_id, "ok": True, "result": result, "error": None}
        if env.operation not in cleanup_ops:
            self.idempotency[env.idempotency_key] = response
            self._idempotent_envs[env.idempotency_key] = env
        self._invalidate_after_cleanup(env)
        return response

    def _invalidate_after_cleanup(self, env: Envelope) -> None:
        """Rollback operations invalidate cached mutations they undid."""
        field = {
            "site.drop": "site_name",
            "routing.remove": "hostname",
            "relay.stop": "tenant_id",
        }.get(env.operation)
        if not field:
            return
        victim = env.params.get(field)
        stale = [k for k, e in self._idempotent_envs.items()
                 if e.params.get(field) == victim]
        for key in stale:
            self.idempotency.pop(key, None)
            self._idempotent_envs.pop(key, None)

    def _dispatch(self, env: Envelope) -> dict[str, Any]:
        p = env.params
        op = env.operation
        site = p.get("site_name", "")
        if op == "site.create":
            self.state["sites"][site] = {"running": True, "version": "16.64.0", "config": {}, "apps": []}
            return {"site_name": site}
        if op == "site.adopt":
            if site not in self.state["sites"]:
                self.state["sites"][site] = {"running": True, "version": "16.64.0", "config": {}, "apps": [], "adopted": True}
            return {"site_name": site}
        if op == "site.install_apps":
            self.state["sites"][site]["apps"] = sorted(set(self.state["sites"][site]["apps"]) | set(p.get("apps", [])))
            return {"installed": p.get("apps", [])}
        if op == "site.set_config":
            self.state["sites"][site]["config"][p["key"]] = p["value"]
            return {}
        if op == "site.apply_runtime_config":
            cfg = p.get("config", {})
            self.state["sites"][site]["config"].update(cfg)
            return {"config_version": cfg.get("config_version", 1)}
        if op == "site.migrate":
            return {"version": self.state["sites"][site]["version"]}
        if op == "site.backup":
            return {"backup_ref": f"backup://{site}/{uuid.uuid4().hex[:12]}"}
        if op == "site.restore":
            return {}
        if op == "site.drop":
            self.state["sites"].pop(site, None)
            return {}
        if op == "site.status":
            info = self.state["sites"].get(site)
            if not info:
                return {"running": False, "version": None, "db_size": 0}
            return {"running": info["running"], "version": info["version"], "db_size": 4096}
        if op in ("relay.start", "relay.stop", "relay.status"):
            tid = p["tenant_id"]
            state = "running" if op == "relay.start" else "stopped"
            if op != "relay.status":
                self.state["relays"][tid] = f"relay-{tid}"
            elif tid not in self.state["relays"]:
                state = "stopped"
            return {"container": self.state["relays"].get(tid), "state": state}
        if op == "routing.upsert":
            self.state["routing"][p["hostname"]] = p["upstream"]
            return {}
        if op == "routing.remove":
            self.state["routing"].pop(p["hostname"], None)
            return {}
        if op == "smoke.run":
            return {"checks": [{"name": "ping", "ok": True, "detail": "pong"}]}
        return {}
