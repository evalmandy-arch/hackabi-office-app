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
5. **Editor document tools on Flow's own agent.** The Flow launcher in editors
   uses Flow's built-in `frappe/Flow` agent. `ho_tenant/flow_editor.py` attaches
   four Home Office tools to it: `read_open_document` (identity + live content of
   the open editor, asked over Frappe realtime and answered by the Suite page's
   `flowEditorBridge`), `edit_open_document` (approval-gated insert at caret /
   replace selection through the editor's own `ai-write` path), and
   `list_documents` / `read_document` for identifying and reading saved Drive
   Office files. The editor page reports its open document's metadata
   (`EditorAiHost` + `useOfficeEngine.readContext`) and the engine frames answer
   a `context` request from their live state. The legacy `Editor Assistant`
   agent remains read-only and `public=0`.
6. **Audit without content.** `Suite AI Log` stores metadata only; prompts and
   document content are never logged.

## Where it lives

- Gateway: `server/suite/suite_core/ai/gateway.py`, `server/suite/suite_core/api/ai.py`
- Flow adapter: `server/flow_ai_adapter/adapter.py`
- Flow bootstrap: `server/ho_tenant/ho_tenant/flow_config.py`
- Editor Flow host: `server/frontend/src/components/office/EditorAiHost.vue`,
  `server/frontend/src/utils/flowEditorBridge.ts`,
  `server/frontend/src/utils/officeEngine.ts`
- Editor Flow tools: `server/ho_tenant/ho_tenant/flow_editor.py` (hook in
  `server/ho_tenant/ho_tenant/hooks.py`; attached after migrate in
  `server/ho_tenant/ho_tenant/setup.py`)
- Engine context replies: `server/unified_office/hosts/*/suite-host.js` and
  `hosts/opencalc/editor-host.js`
- Launcher: `server/frontend/src/apps/registry.ts`; the Flow tile and editor
  button use Flow's original icon (`assets/app-logos/flow.png`).
