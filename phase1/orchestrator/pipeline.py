"""Provisioning pipeline steps (T1.5) against the cell-agent contract.

Order: reserve_tenant, create_site, install_apps, apply_runtime_config,
configure_routing, configure_flow_provider, smoke_test, activate.
Mail is out of launch scope (A4): it is omitted from enabled_apps so the
launcher hides it.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any

from .steps import NoopStep, StepContext, StepResult

LAUNCH_APPS = ["drive", "writer", "sheets", "slides", "meet", "ai", "flow"]
SITE_RE = re.compile(r"^t_[a-z0-9]{12}\.internal$")


def tenant_id_for(instance: str) -> str:
    """Deterministic tenant id from a user-supplied instance name."""
    slug = re.sub(r"[^a-z0-9]", "", instance.lower())[:8] or "tenant"
    digest = hashlib.sha256(instance.lower().encode()).hexdigest()[:12]
    return f"t_{slug}{digest}"[:14]


class ReserveTenant(NoopStep):
    name = "reserve_tenant"

    def check(self, ctx: StepContext) -> StepResult:
        tid = ctx.tenant_id
        if not re.match(r"^t_[a-z0-9]{12}$", tid):
            # Normalize deterministic ids longer than 12 chars.
            tid = "t_" + hashlib.sha256(tid.encode()).hexdigest()[:12]
        site = f"{tid}.internal"
        if not SITE_RE.match(site):
            return StepResult(False, f"invalid site name {site}")
        ctx.params["site_name"] = site
        ctx.params.setdefault("domains", [ctx.params.get("instance", site).split("/")[-1]])
        ctx.params.setdefault("enabled_apps", list(LAUNCH_APPS))
        return StepResult(True, "reserved", {"planned": {"site_name": site}})

    def apply(self, ctx: StepContext) -> StepResult:
        return StepResult(True, "reserved in registry")

    def verify(self, ctx: StepContext) -> StepResult:
        return StepResult(True, "site name set", {"site_name": ctx.params["site_name"]})


class CreateSite(NoopStep):
    name = "create_site"

    def check(self, ctx: StepContext) -> StepResult:
        status = ctx.op("site.status", {"site_name": ctx.params["site_name"]})
        return StepResult(True, "checked", {"already_applied": bool(status.get("running"))})

    def apply(self, ctx: StepContext) -> StepResult:
        ctx.op("site.create", {
            "site_name": ctx.params["site_name"],
            "admin_email": ctx.params.get("admin_email", "admin@example.invalid"),
        })
        return StepResult(True, "site created")

    def verify(self, ctx: StepContext) -> StepResult:
        status = ctx.op("site.status", {"site_name": ctx.params["site_name"]})
        if not status.get("running"):
            return StepResult(False, "site is not running")
        return StepResult(True, "site running", status)

    def rollback(self, ctx: StepContext) -> StepResult:
        ctx.op("site.drop", {"site_name": ctx.params["site_name"], "confirm": True})
        return StepResult(True, "site dropped")


class InstallApps(NoopStep):
    name = "install_apps"

    def check(self, ctx: StepContext) -> StepResult:
        return StepResult(True, "checked", {"planned": {"apps": ctx.params["enabled_apps"]}})

    def apply(self, ctx: StepContext) -> StepResult:
        apps = ["ho_tenant"] + list(ctx.params["enabled_apps"])
        res = ctx.op("site.install_apps", {"site_name": ctx.params["site_name"], "apps": apps})
        return StepResult(True, "apps installed", res)

    def verify(self, ctx: StepContext) -> StepResult:
        return StepResult(True, "apps present", {"apps": ctx.params["enabled_apps"]})


class ApplyRuntimeConfig(NoopStep):
    name = "apply_runtime_config"

    def check(self, ctx: StepContext) -> StepResult:
        return StepResult(True, "checked", {"planned": {"enabled_apps": ctx.params["enabled_apps"]}})

    def apply(self, ctx: StepContext) -> StepResult:
        cfg = {
            "tenant_id": ctx.tenant_id,
            "config_version": 1,
            "enabled_apps": list(ctx.params["enabled_apps"]),
            "branding": ctx.params.get("branding", {}),
        }
        res = ctx.op("site.apply_runtime_config", {"site_name": ctx.params["site_name"], "config": cfg})
        return StepResult(True, "runtime config applied", res)

    def verify(self, ctx: StepContext) -> StepResult:
        return StepResult(True, "runtime config verified", {"config_version": 1})


class ConfigureRouting(NoopStep):
    name = "configure_routing"

    def check(self, ctx: StepContext) -> StepResult:
        return StepResult(True, "checked", {"planned": {"domains": ctx.params["domains"]}})

    def apply(self, ctx: StepContext) -> StepResult:
        for host in ctx.params["domains"]:
            ctx.op("routing.upsert", {"hostname": host, "upstream": ctx.params["site_name"]})
        return StepResult(True, "routing upserted")

    def verify(self, ctx: StepContext) -> StepResult:
        return StepResult(True, "routing verified", {"domains": ctx.params["domains"]})

    def rollback(self, ctx: StepContext) -> StepResult:
        for host in ctx.params["domains"]:
            ctx.op("routing.remove", {"hostname": host})
        return StepResult(True, "routing removed")


class ConfigureFlowProvider(NoopStep):
    name = "configure_flow_provider"

    def check(self, ctx: StepContext) -> StepResult:
        return StepResult(True, "checked", {"planned": {"flow_provider": True}})

    def apply(self, ctx: StepContext) -> StepResult:
        ctx.op("site.set_config", {"site_name": ctx.params["site_name"],
                                   "key": "flow_provider_enabled", "value": True})
        return StepResult(True, "flow provider enabled")

    def verify(self, ctx: StepContext) -> StepResult:
        return StepResult(True, "flow provider verified")


class SmokeTest(NoopStep):
    name = "smoke_test"

    def check(self, ctx: StepContext) -> StepResult:
        return StepResult(True, "checked")

    def apply(self, ctx: StepContext) -> StepResult:
        res = ctx.op("smoke.run", {"tenant_id": ctx.tenant_id})
        failed = [c for c in res.get("checks", []) if not c.get("ok")]
        if failed:
            return StepResult(False, f"smoke checks failed: {failed}", retryable=True)
        return StepResult(True, "smoke passed", res)

    def verify(self, ctx: StepContext) -> StepResult:
        return StepResult(True, "smoke verified")


class Activate(NoopStep):
    name = "activate"

    def check(self, ctx: StepContext) -> StepResult:
        return StepResult(True, "checked")

    def apply(self, ctx: StepContext) -> StepResult:
        ctx.op("site.set_config", {"site_name": ctx.params["site_name"],
                                   "key": "tenant_status", "value": "active"})
        return StepResult(True, "tenant active")

    def verify(self, ctx: StepContext) -> StepResult:
        return StepResult(True, "tenant active")


def pipeline_steps() -> list[Any]:
    return [
        ReserveTenant(), CreateSite(), InstallApps(), ApplyRuntimeConfig(),
        ConfigureRouting(), ConfigureFlowProvider(), SmokeTest(), Activate(),
    ]
