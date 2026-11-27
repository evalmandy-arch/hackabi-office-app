# GenOffice AI extraction audit

**Date:** 2026-11-27
**Source:** `genspark-ai/genoffice` @ `19a389b39be75f611ec21dcda4a7b91a658239d2`
(pin in `../upstreams/upstreams.lock.json`; `branch: main`, `commit_date: 2026-11-14`)
**Method:** remote tree + raw-file inspection of the exact pin through the GitHub API.
No clone, build, test run or code import was performed by this audit.

## Question

Can GenOffice's AI code replace or accelerate the Suite's current AI work, and
if so, which exact files should be reused?

## Answer

**Partly.** One package is a strong reuse candidate (`packages/agent-core`).
Two areas are worth mining for *design* (`packages/cli` MCP schemas and the
per-app skills/prompts). The provider runtime and all AI UI should **not** be
copied. No second agent runtime and no second provider/key store should exist.

Do not add Pydantic AI. If `agent-core` is adopted, it becomes the one runtime;
if it is rejected after the spike, the existing OpenDoc dock + Frappe gateway
stays as-is and only patterns are ported.

## Repository shape at the pin

- 6,628 blobs; 668 paths match AI/agent/MCP/skill/prompt/provider/tool names.
- `packages/agent-core`: 16 source files + 17 test files.
- `packages/ai-provider`: 26 source files + ~45 test files.
- `packages/cli/src/mcp`: server, tool factory, op schemas, per-domain tools.
- Every app (`docs`, `sheets`, `slides`, `pdf`, `html`, `markdown`) has its own
  `src/renderer/ai/AiPanel.tsx` plus local ops, redaction and edit-queue files.
- `ee/` contains exactly two blobs at this pin: `ee/LICENSE`, `ee/README.md`.

## Candidate table

| Candidate (exact paths) | License evidence | Verdict | Reason |
|---|---|---|---|
| `packages/agent-core/package.json`, `src/{index,types,skill,loop,stream-text,redact-core,redact-range,sanitize-payload}.ts`, `tests/*.test.ts` | package `"license": "Apache-2.0"`; no runtime `dependencies`, only `typescript`/`vitest` devDeps | **REUSE (conditional)** | Generic ReAct loop with pluggable `AgentSkill` and `AgentTransport`; rollback hook (`snapshotBefore`), claimed-action guard, compaction, abort, redaction rules. It is the only piece that is genuinely decoupled from Electron and from GenOffice's editors. |
| `packages/agent-core/src/electron-transport.ts` | same package | **SKIP** | Types-only IPC stream adapter. Re-exported by `src/index.ts`, but harmless; use explicit submodule imports and implement our own `AgentTransport` over the Frappe gateway. |
| `packages/ai-provider/**` (e.g. `src/providers.ts`, `src/registry.ts`, `src/protocols/*.ts`, `src/codex-app-server.ts`) | `"license": "Apache-2.0"`, but depends on `@genoffice/agent-core` and carries Genspark account/endpoint logic | **DO NOT REUSE** | LiteLLM is the only provider boundary (`server/suite/suite_core/ai/gateway.py`). Duplicate provider registry, BYOK and proxy defaults would create a second key/config surface. Our OpenDoc-derived adapters are already vendored in `patches/opencalc/ai/ai_provider_adapters.mjs` and `patches/openpresent/ai/ai_provider_adapters.mjs` (see `DECISION-REVISIONS.md` ADR-REV-010). At most borrow error-normalisation *patterns* (overload/region/network/output cap). |
| `packages/cli/src/mcp/{op-schemas,tools,server}.ts`, `apps/shell/src/main/mcp/**` | Apache-2.0 root; `@modelcontextprotocol/sdk ^1.32.1`, `zod ^4.6.7` | **REUSE AS DESIGN** | `op-schemas.ts` derives a compact, client-safe tool schema from one guide catalog; `tools.ts` maps parameters to CLI commands; `mcp-server.ts` is Electron-main-process and loopback-only. Port the schema shape and "one source for model schema and executor" rule into our MCP registry. Do not copy the server or spawn the CLI. |
| `apps/sheets/src/renderer/ai/prompts/**`, `apps/slides/src/renderer/ai/prompts/**`, `packages/pptx-ops/src/prompts/ops/**`, `packages/agent-core/src/{attached-skills,imported-skill,knowledge-base-skill,cli-skill}.ts` | Apache-2.0 public tree | **REUSE AS CONTENT** (license + provenance review) | Skills and prompt guides are portable text. They must be re-scoped to our workflows and approval rules; they are not tied to a serializer. |
| `packages/agent-core/src/redact-core.ts`, `src/skill.ts` (`verifyResponse` / claimed-action guard), `apps/sheets/src/renderer/ai/response-verify.ts`, `apps/slides/src/renderer/ai/slide-qc.ts` | Apache-2.0 public tree | **REUSE AS PATTERNS** | Withheld spans via `{{label}}`, payload sanitisation, guard against "I selected/located X" with no tool call, and post-generation QC. Our Drive revisions and engine undo already own rollback mechanics; do not introduce another diff store. |
| `apps/*/src/renderer/ai/AiPanel.tsx`, `EditQueueCard.tsx`, `edit-queue.ts`, `transport.ts`, `packages/ui/src/Ai*.tsx` | Apache-2.0 public tree | **DO NOT REUSE** | Each panel is wired to its own renderer primitives, Electron IPC transport and Genspark proxy defaults. Our engine docks already delegate to the Suite page over `suiteOffice`, use one shared model, and keep writes in engine-native single-undo paths (ADR-REV-010). Copying a panel would ship another vendor's AI product and a second write layer. |
| `ee/**` | `ee/LICENSE`: "NOT covered by the Apache License 2.0"; development/testing only, hosted/production use requires an enterprise agreement | **EXCLUDED** | Permanent boundary in `AGENTS.md`, `docs/LICENSING.md` and `docs/CODE-REUSE-PLAYBOOK.md`. Never import from `ee/`, directly or transitively. |
| Fonts, logos, `NOTICE` assets | `NOTICE`: THIRD-PARTY-NOTICES.txt generated at packaging time, not committed; fonts OFL with SPDX allowlist | **DO NOT COPY ASSETS** | If any asset were copied, notices and SPDX metadata must travel with it. The audit recommends text-only reuse, so no font/logo binary is needed. |

## What would actually change if `agent-core` is adopted

**Reused verbatim (Apache-2.0, exact pin, provenance entry required):**
`packages/agent-core/src/{index,types,skill,loop,stream-text,redact-core,redact-range}.ts`
plus their tests. All other GenOffice packages stay untouched upstream.

**New code we must write (not copied):**

1. A `SuiteAgentTransport` implementing `AgentTransport.stream(request, callbacks)`
   against `POST /api/method/suite.suite_core.api.ai.stream` → LiteLLM. It must
   emit `AgentStreamCallbacks` deltas, tool calls, usage, stop reason and `onDone`
   on cancel, and carry no provider key in the browser.
2. `SuiteSkill` adapters built from `suite/suite_core/ai/workflows.py`: each
   supplies `systemPrompt`, `tools` (JSON Schema from our MCP registry),
   `buildContext()` from the open document, `executeTool()` through Frappe
   permission-checked tool handlers, and `verifyResponse()` for the claimed-action guard.
3. Tool handlers wrapping the existing MCP registry. Consequential actions
   (send mail, share, delete, sign) still require explicit approval.

**Deliberately unchanged:** LiteLLM gateway and admin SSO, Frappe audit log
(`Suite AI Log`, metadata only), engine-local docks, `?hostIo=1` Save path, and
engine-native insert/replace commands. No new writer/serializer for DOCX/XLSX/PPTX.

**Test proving the gap:** a contract test drives one `AgentLoop` turn through the
new transport and a tool call, asserts the handler receives a Frappe
user/tenant-scoped context, asserts an unapproved consequential action is
refused, and asserts the existing Calc TSV-insert and Present text-replace
round-trip tests still pass with one undo.

## Decision and next gate

Adopt `agent-core` only after a time-boxed spike proves:

- the transport seam works against the Frappe/LiteLLM endpoint without any
  Genspark endpoint or provider key;
- the vendored files typecheck in our frontend build;
- the bundle cost and compaction behaviour are acceptable;
- no second provider registry, key store, AI panel or write path is introduced.

If the spike fails, port only the skills/prompt content and the validation
patterns. In either case: no Pydantic AI, no GenOffice `ee/`, no GenOffice
provider runtime, no GenOffice UI.

## Spike result (2026-11-27)

The time-boxed spike **passed its first gate**:

- Vendored `packages/agent-core` source + tests verbatim into
  `server/frontend/src/ai/agent-core/` (36 files, Apache-2.0, pin above).
- `vitest run src/ai/agent-core/tests` → **17 files, 272 tests passed** with the
  Suite's own toolchain. The only change was the build-only `tsconfig.json`
  `extends` target; no source or test file was edited.
- Added Suite-authored `suiteAgentTransport.ts` (Frappe/LiteLLM seam) and
  `suiteSkill.ts` (permission/approval/guard bridge) plus
  `agent.spike.test.ts` → **3 tests passed**, proving:
  1. one `AgentLoop` tool call executes with a Frappe user/tenant context and a
     pre-tool engine snapshot;
  2. a consequential tool is refused without approval, and a false "I sent …"
     claim is corrected by `verifyResponse`;
  3. cancelling the transport settles cleanly with no error.

**Still open before this ships:** the server needs a streaming endpoint with
tool-call deltas; the current `ai.chat` endpoint is non-streaming and accepts
no tool schemas, so `SuiteAgentTransport` currently emits one delta and folds
tool results into a user turn. No editor dock is wired to the loop yet.

This is a follow-on ADR candidate. It should not land while the current AI SSO
and Writer ribbon fixes are still being stabilised.
