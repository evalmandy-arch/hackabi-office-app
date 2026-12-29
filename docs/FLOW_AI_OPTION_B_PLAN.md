# Plan: Option B — full Flow engine as Home Office's single AI backend

Decision: **Option B** (full Flow sessions/tools inside all three editor AI
layers), recorded as DECISIONS #34. Flow replaces New API as the only AI
backend; Suite keeps its settings, quota/audit log and BYOK surface, and the
OpenDoc / OpenCalc / OpenPresent editor bundles stay untouched.

## Architecture

```
Editor ai_provider.mjs (OpenAI Chat Completions wire contract)
  -> suite/suite_core/ai/gateway.py  (settings, budget, Suite AI Log, BYOK, streaming)
  -> ho-flow-ai-adapter (new, OpenAI-compat face on Flow)
       GET  /v1/models               <- Flow Model
       POST /v1/chat/completions     <- POST /sessions, POST /sessions/{sid}/run (SSE -> chat.completion.chunk)
       GET  /mcp-rest/tools/list     <- Flow Tool (or mcp_enabled=0)
  -> Flow daemon on the host bench (site1.local): agent instructions, 25 tools,
     approval gates, memory, knowledge, usage, exact GLM-4.7-Flash model.
```

The adapter reuses one Flow session per `(tenant_id, user, agent_id)` and
translates Flow SSE events (`delta`, `tool_call`, `approval_required`, `usage`,
`done`) into OpenAI chunks or a complete response. `approval_required` emits a
visible notice and is recorded in `approvals`. `server/suite/suite_core/ai/gateway.py`
gains `complete_stream()` for live typing and rejects lowercase `glm-4.7-flash`.

## Exact configuration (rollout)

| Setting | Value |
| --- | --- |
| `Suite AI Settings.enabled` | `1` |
| `Suite AI Settings.gateway_url` | `http://ho-flow-ai-adapter:4010` (on `home-office_suite_default`, or loopback shim in `office-backend-1`) |
| `Suite AI Settings.gateway_key` | `<HO_FLOW_ADAPTER_TOKEN>` (from SecretStore; 600 file on host) |
| `Suite AI Settings.model` | **`GLM-4.7-Flash`** (exact casing; lowercase silently stops emitting `tool_calls`) |
| `FLOW_DAEMON_URL` / `FLOW_DAEMON_SECRET` | Flow loopback daemon on host bench, `flow_server_secret` from 600 file |
| `HO_FLOW_AGENT_ID` | pinned Flow Agent id |
| `HO_FLOW_MCP_ENABLED` | `1` (exposes Flow Tool list) or `0` (empty list) |
| `_BYOK_BASES["newapi"]` | repointed at `http://ho-flow-ai-adapter:4010/v1` (or disable BYOK) |

Cross-site boundary: never expose Flow's daemon directly to the container
network. Put the adapter on `home-office_suite_default` with bearer auth, or a
thin shim in `office-backend-1` calling Flow on host loopback with the site's
`flow_server_secret`.

## Steps

1. **Adapter implementation + CI (this change)**: `flow_ai_adapter/` with
   `FlowClient`, SSE→OpenAI translation, session reuse, auth, `/v1/models`,
   `/mcp-rest/tools/list`; `tests/test_flow_ai_adapter.py` (fake Flow daemon);
   `gateway.py` streaming + exact-casing guard; CI job `flow-ai-adapter`.
2. **Deploy adapter** next to the host bench, configure `FLOW_DAEMON_URL`,
   `FLOW_DAEMON_SECRET`, `HO_FLOW_ADAPTER_TOKEN`, `HO_FLOW_AGENT_ID`; connect to
   `home-office_suite_default` with bearer auth only.
3. **Flip `Suite AI Settings`** to the table above; verify editor AI calls in
   OpenDoc, OpenCalc and OpenPresent produce streamed text **and** `tool_calls`
   from Flow's 25 tools; verify approval gates and `Suite AI Log` rows.
4. **Decommission New API**: remove `/root/ai/docker-compose.yml` and `/ai`
   nginx routes after a backup; repoint or hide the launcher `AI` tile (e.g. to
   Flow's UI), keeping customer-facing launcher names only.
5. **Post-launch verification checklist**: one backend (no New API processes),
   exact model casing enforced, tool calls emitted, approval gate visible,
   per-user budget/audit intact, BYOK either repointed or disabled.

## Track C refinements (post-release)

- **Target site**: the adapter targets **the Home Office site's own Flow daemon
  (`office.internal`)** via `FLOW_DAEMON_URL`, NOT the host-bench `site1.local`
  assumed in the initial rollout sketch. No cross-site daemon call.
- **Identity**: requests run as the **end user** (`frappe.session.user` passed
  as `body["user"]` by `gateway.complete_stream()`); `Guest` and
  `Administrator` are refused by the adapter.
- **Agent**: dedicated **read-only "Editor Assistant"** Flow agent
  (`HO_FLOW_AGENT_ID="Editor Assistant"`, default in `from_env()`).
- **Approvals**: Flow `approval_required` events are surfaced as visible
  notices and recorded in `approvals`; `auto_approve` is rejected with HTTP 403
  — never auto-approved.
- **Sessions**: one Flow session per `(tenant_id, user, doc)` — reusing a
  session within one document, never sharing across documents or users.
- **Gateway retained**: `Suite AI Settings`, `Suite AI Log`, per-user budget and
  BYOK remain in `suite/suite_core/ai/gateway.py`, which streams live typing
  from the adapter.
- **Real-Flow CI job**: `flow-ai-real` runs `tests/test_flow_real_chain.py`
  against a Flow-daemon emulator backed by a **mock OpenAI-compatible model
  server**, asserting end-user identity, Editor Assistant agent, per-document
  session isolation, approval surfacing and exact `GLM-4.7-Flash` model.

## Estimate

~½ day implementation (done in this change), ~½ day rollout and verification.
