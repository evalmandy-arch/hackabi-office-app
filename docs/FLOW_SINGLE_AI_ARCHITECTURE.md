# Single AI architecture: Flow is the only AI stack

Decision 36. Flow (`frappe.flow`, served at `/flow`) is the single AI
architecture for Home Office. Editors and Suite AI surfaces are thin clients of
it; no editor holds a provider key, provider choice, model setting or
auto-approval switch.

```
Writer / Sheets / Slides / PDF  +  Suite AI
        |  same-origin Frappe endpoints
        v
suite.suite_core.ai.gateway
  - Suite AI Settings: enabled=1, gateway_url=http://ho-flow-ai-adapter:4010,
    model=GLM-4.7-Flash, allow_user_byok=0
  - the only outbound AI path in Frappe; no BYOK branch
        |  OpenAI-compatible /v1/chat/completions
        v
ho-flow-ai-adapter (Option B, bearer token, UDS to Flow daemon)
  - end-user identity, one Flow session per (tenant, user, doc)
  - agent "Editor Assistant" (read-only, public=0)
  - approvals surfaced; auto-approve rejected
        v
office-flow daemon -> Z.ai provider -> GLM-4.7-Flash
```

## Invariants

1. **One outbound path.** `server/suite/suite_core/ai/gateway.py` always calls
   the configured Flow adapter. Personal provider keys (BYOK) are disabled,
   ignored, and cannot be saved; `allow_user_byok` is forced to 0.
2. **One AI tile.** The launcher shows **Flow** (the former "Assistant" tile)
   and no legacy New API `/ai/` tile.
3. **Uniform editor UI = Flow's own UI.** Writer, Sheets, Slides and PDF open
   Frappe's official Flow launcher panel (`frappe.flow.chat` island, served
   with the same agents, models, skills, approval mode and Flow configuration
   as `/flow`); the editor's floating **Flow** button calls `window.flow.open()`.
   Engine-side AI docks remain hidden.
4. **No editor-level AI settings.** The editor drawer has no provider/model/
   key form and no approval bypass. The engine's standalone provider settings
   (OpenDoc `Settings -> AI and add-ins`, OpenCalc/OpenPresent provider form)
   and legacy engine AI docks are hidden in Suite (`utils/engineAiUi.ts` and
   `ai_dock.css`). The only configuration surface is the central Suite AI
   Settings / Flow admin; approvals are always prompted and audited
   (`always_allow_edit` is permanently false).
5. **Read-only editor agent.** The Flow agent for editors is `Editor Assistant`
   with read tools only and `public=0`; edits are proposed and applied only
   after explicit user approval in the editor.
6. **Audit without content.** `Suite AI Log` stores metadata only; prompts and
   document content are never logged.

## Where it lives

- Gateway: `server/suite/suite_core/ai/gateway.py`, `server/suite/suite_core/api/ai.py`
- Flow adapter: `server/flow_ai_adapter/adapter.py`
- Flow bootstrap: `server/ho_tenant/ho_tenant/flow_config.py`
- Editor drawer: `server/frontend/src/components/office/SuiteAiDock.vue`,
  `EditorAiHost.vue`, `server/frontend/src/ai/useSuiteAgent.ts`
- Launcher: `server/frontend/src/apps/registry.ts`
