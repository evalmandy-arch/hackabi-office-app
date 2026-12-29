"""Step contract and journaled execution (T1.4).

Rules:
  - check never writes; it returns what would change in data['planned'].
  - apply is idempotent: a second run with the same inputs is a no-op.
  - verify reads back the applied state and fails if it differs.
  - rollback undoes apply from the journal, not from inputs.
  - retryable failures are retried up to max_retries=3 with backoff.
Every step run produces a journal row (Deployment Job Step).
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class StepResult:
    ok: bool
    detail: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    retryable: bool = False


@dataclass
class StepContext:
    tenant_id: str
    cell_id: str
    agent: Any
    params: dict[str, Any] = field(default_factory=dict)
    journal: dict[str, dict[str, Any]] = field(default_factory=dict)
    job_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def op(self, operation: str, params: dict[str, Any], *, idempotency_key: str | None = None) -> dict[str, Any]:
        # Reads and smoke checks must observe live state, so they get a fresh key.
        if idempotency_key is None and operation not in ("site.status", "smoke.run"):
            # Tenant-scoped key makes a re-deploy a no-op across jobs.
            idempotency_key = f"{self.tenant_id}:{operation}:{json.dumps(params, sort_keys=True)}"
        env = _Envelope(
            request_id=uuid.uuid4().hex,
            tenant_id=self.tenant_id,
            operation=operation,
            params=params,
            issued_at=int(time.time()),
            idempotency_key=idempotency_key or uuid.uuid4().hex,
        )
        try:
            resp = self.agent.call(env)
        except Exception as exc:  # AgentClient raises AgentError(code, message)
            code = getattr(exc, "code", "agent_error")
            raise StepFailure(code, str(exc), retryable=code == "agent_unavailable") from exc
        if isinstance(resp, dict) and resp.get("ok") is False:
            err = resp.get("error") or {}
            raise StepFailure(err.get("code", "agent_error"), err.get("message", "agent failed"),
                              retryable=err.get("code") == "agent_unavailable")
        if isinstance(resp, dict) and "result" in resp:
            return resp["result"] or {}
        return resp or {}


class _Envelope:
    """Wire-equivalent envelope (matches phase1.cell.protocol.Envelope)."""

    def __init__(self, request_id: str, tenant_id: str, operation: str, params: dict[str, Any],
                 issued_at: int, idempotency_key: str) -> None:
        self.request_id = request_id
        self.tenant_id = tenant_id
        self.operation = operation
        self.params = params
        self.issued_at = issued_at
        self.idempotency_key = idempotency_key

    def to_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "tenant_id": self.tenant_id,
            "operation": self.operation,
            "params": self.params,
            "issued_at": self.issued_at,
            "idempotency_key": self.idempotency_key,
        }


class StepFailure(Exception):
    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class Step(Protocol):
    name: str

    def check(self, ctx: StepContext) -> StepResult: ...
    def apply(self, ctx: StepContext) -> StepResult: ...
    def verify(self, ctx: StepContext) -> StepResult: ...
    def rollback(self, ctx: StepContext) -> StepResult: ...


class NoopStep:
    """Base for steps whose apply has nothing to undo."""

    def rollback(self, ctx: StepContext) -> StepResult:
        return StepResult(True, "nothing to roll back")


class Journal:
    """Journal of step attempts; rows match Deployment Job Step fields.

    By default rows stay in memory. A durable runner passes ``sink`` so every
    row is persisted as it is recorded (streaming job progress) and reloads
    completed steps from the store before resuming a job.
    """

    def __init__(self, sink: Any = None) -> None:
        self.rows: list[dict[str, Any]] = []
        self.sink = sink

    def record(self, ctx: StepContext, step: str, phase: str, result: StepResult,
               started: float, *, status: str | None = None) -> None:
        row = {
            "job": ctx.job_id,
            "name": step,
            "phase": phase,
            "status": status or ("completed" if result.ok else "failed"),
            "started_at": started,
            "ended_at": time.time(),
            "detail": result.detail,
            "data_json": json.dumps(result.data, sort_keys=True),
        }
        self.rows.append(row)
        if self.sink is not None:
            self.sink(row)


def completed_from_rows(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Rebuild the resume journal from persisted Deployment Job Step rows."""
    journal: dict[str, dict[str, Any]] = {}
    # A rollback means earlier steps no longer hold; resume must re-run them.
    if any(r.get("phase") == "rollback" for r in rows):
        return journal
    for row in rows:
        if row.get("phase") == "rollback":
            continue
        if row.get("name") and row.get("status") == "completed":
            try:
                data = json.loads(row.get("data_json") or "{}")
            except ValueError:
                data = {}
            journal[row["name"]] = {"status": "completed", "planned": None, "data": data}
    return journal


def run_pipeline(
    steps: list[Step],
    ctx: StepContext,
    journal: Journal | None = None,
    *,
    max_retries: int = 3,
    backoff: float = 0.0,
) -> list[dict[str, Any]]:
    journal = journal or Journal()
    applied: list[Step] = []
    for step in steps:
        # Resume: skip steps already completed in this job's journal.
        done = ctx.journal.get(step.name, {}).get("status") == "completed"
        started = time.time()
        if done:
            journal.record(ctx, step.name, "resume", StepResult(True, "already completed"), started)
            continue
        try:
            checked = step.check(ctx)
            if not checked.ok:
                raise StepFailure("precheck_failed", checked.detail, retryable=checked.retryable)
            planned = checked.data.get("planned")
            already_applied = checked.data.get("already_applied", False)
            if not already_applied:
                retryable = False
                detail = ""
                for attempt in range(max_retries):
                    try:
                        result = step.apply(ctx)
                    except StepFailure as exc:
                        result = StepResult(False, str(exc), retryable=exc.retryable)
                    if result.ok:
                        break
                    retryable, detail = result.retryable, result.detail
                    journal.record(ctx, step.name, "apply", result, started,
                                   status="retrying" if result.retryable else "failed")
                    if not result.retryable or attempt == max_retries - 1:
                        raise StepFailure("apply_failed", result.detail)
                    time.sleep(backoff * (2 ** attempt))
                else:
                    raise StepFailure("apply_failed", detail)
                applied.append(step)
            verified = step.verify(ctx)
            if not verified.ok:
                raise StepFailure("verify_failed", verified.detail, retryable=verified.retryable)
            ctx.journal[step.name] = {"status": "completed", "planned": planned, "data": verified.data}
            journal.record(ctx, step.name, "verify", verified, started)
        except StepFailure as exc:
            journal.record(ctx, step.name, "failed", StepResult(False, str(exc)), started)
            for prior in reversed(applied):
                rb_started = time.time()
                rb = prior.rollback(ctx)
                journal.record(ctx, prior.name, "rollback", rb, rb_started)
            raise
    return journal.rows
