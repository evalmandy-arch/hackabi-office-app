"""Durable provisioning runner for the Phase 1 control plane.

Connects a Deployment Job + Tenant record to the pipeline steps and a cell
agent. Every step attempt is persisted as a Deployment Job Step row as it is
recorded (streaming progress), a crashed/retried job resumes from its completed
rows, and a terminal failure leaves the job records in place for audit while
the pipeline rolls back applied steps.
"""
from __future__ import annotations

from typing import Any, Callable, Mapping

from phase1.control.registry import APIError, Registry
from .pipeline import pipeline_steps
from .steps import Journal, StepContext, completed_from_rows, run_pipeline

AgentFactory = Callable[[str], Any]


def _resolve_agent(agents: Mapping[str, Any] | AgentFactory, cell: str) -> Any:
    if isinstance(agents, Mapping):
        agent = agents.get(cell)
    elif callable(agents):
        agent = agents(cell)
    else:
        agent = None
    if agent is None:
        raise APIError("agent_unavailable", f"no cell agent configured for {cell}")
    return agent


def provision_runner(
    agents: Mapping[str, Any] | AgentFactory,
    *,
    max_retries: int = 3,
    backoff: float = 0.0,
    step_factory: Callable[[], list[Any]] = pipeline_steps,
) -> Callable[[dict[str, Any], dict[str, Any], Registry], list[dict[str, Any]]]:
    """Build a ControlAPI runner bound to one or more cell agents.

    ``agents`` is either a mapping ``{cell_id: agent}`` (an ``AgentClient`` for
    a real cell or a ``FakeCellAgent`` in tests) or a factory returning the
    agent for a cell id.
    """

    def runner(job: dict[str, Any], tenant: dict[str, Any], registry: Registry) -> list[dict[str, Any]]:
        cell = tenant.get("cell") or "cell-0"
        agent = _resolve_agent(agents, cell)
        full = registry.get_tenant(tenant["id"])
        domains = [d["hostname"] for d in full.get("domains", [])]
        instance = domains[0] if domains else f"t-{tenant['tenant_id'][2:]}.suite.internal"
        ctx = StepContext(
            tenant["tenant_id"],
            cell,
            agent,
            params={
                "instance": instance,
                "domains": domains,
                "admin_email": tenant.get("admin_email", f"admin@{instance}"),
            },
            job_id=job["id"],
        )
        # Resume from persistent rows for this job (crash/retry), if any.
        try:
            prior_rows = registry.get_job(job["id"]).get("steps", [])
        except APIError:
            prior_rows = []
        ctx.journal = completed_from_rows(prior_rows)

        journal = Journal(sink=lambda row: registry.record_step(**row))
        rows = run_pipeline(
            step_factory(), ctx, journal, max_retries=max_retries, backoff=backoff
        )
        registry.upsert_deployment(
            tenant["id"], cell, ctx.params["site_name"], "active", tenant.get("release_version", "0.1.0")
        )
        registry.put_service_allocation(
            tenant["id"], "cell", cell, config={"site_name": ctx.params["site_name"]}, secret_refs=[]
        )
        registry.set_tenant_status(tenant["id"], "active")
        return rows

    return runner
