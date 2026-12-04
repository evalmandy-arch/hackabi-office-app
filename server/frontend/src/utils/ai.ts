/** Shared client for the Suite's central AI + MCP gateway.
 *
 * Every editor uses this module: no app holds a provider key, a prompt dict
 * or its own provider SDK. The server resolves credentials and workflows.
 */

import { call } from 'frappe-ui'

export type AIStatus = {
  enabled: boolean
  configured: boolean
  model: string
  provider: string
  byok_allowed: boolean
  byok_set: boolean
  byok_provider: string
  mcp_enabled: boolean
  can_configure: boolean
}

export type AIWorkflow = {
  id: string
  label: string
  tools: string[]
}

export type AIResult = {
  text: string
  model: string
  source: 'org' | 'byok'
  workflow: string
}

export const ai = {
  status: () => call('suite.suite_core.api.ai.status') as Promise<AIStatus>,

  workflows: () => call('suite.suite_core.api.ai.workflows_list') as Promise<AIWorkflow[]>,

  mcpTools: () => call('suite.suite_core.api.ai.mcp_tools') as Promise<
    { name: string; description: string }[]
  >,

  execute: (workflow: string, text: string, options: { language?: string; file?: string; use_byok?: boolean } = {}) =>
    call('suite.suite_core.api.ai.execute', {
      workflow,
      text,
      language: options.language || 'en',
      file: options.file || '',
      use_byok: options.use_byok ? 1 : 0,
    }) as Promise<AIResult>,

  saveKey: (values: {
    provider: 'newapi' | 'openai' | 'anthropic' | 'google'
    api_key: string
    base_url?: string
    model?: string
    enabled?: boolean
  }) => call('suite.suite_core.api.ai.save_user_key', {
    provider: values.provider,
    api_key: values.api_key,
    base_url: values.base_url || '',
    model: values.model || '',
    enabled: values.enabled === false ? 0 : 1,
  }) as Promise<AIStatus>,

  clearKey: () => call('suite.suite_core.api.ai.clear_user_key') as Promise<AIStatus>,

  preferences: () => call('suite.suite_core.api.ai.ai_preferences') as Promise<{ always_allow_edit: boolean }>,

  setPreferences: (values: { always_allow_edit: boolean }) =>
    call('suite.suite_core.api.ai.set_ai_preferences', {
      always_allow_edit: values.always_allow_edit ? 1 : 0,
    }) as Promise<{ always_allow_edit: boolean }>,

  /**
   * Chat Completions proxy for the embedded Writer/Slides/Sheets AI docks.
   * Uses fetch so a dock's Stop button can abort the request: `call()` has no
   * signal support and kept generating (and billing) after the user cancelled.
   */
  chat: (request: Record<string, unknown>, purpose = 'chat', signal?: AbortSignal) =>
    fetch('/api/method/suite.suite_core.api.ai.chat', {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        'X-Frappe-CSRF-Token': (window as Window & { csrf_token?: string }).csrf_token || '',
      },
      body: JSON.stringify({ body: JSON.stringify(request), purpose }),
      signal,
    }).then(async (response) => {
      const payload = (await response.json().catch(() => ({}))) as Record<string, unknown>
      if (!response.ok || payload.exc) {
        throw new Error(
          String(payload.message || payload.exception || `The AI request failed (${response.status}).`),
        )
      }
      return (payload.message || {}) as Record<string, unknown>
    }),

  /**
   * Agent turn: the only endpoint allowed to carry tool definitions. Tool calls
   * are returned to the caller for approval — the server never executes them.
   */
  turn: (request: Record<string, unknown>, signal?: AbortSignal) =>
    fetch('/api/method/suite.suite_core.api.ai.turn', {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        'X-Frappe-CSRF-Token': (window as Window & { csrf_token?: string }).csrf_token || '',
      },
      body: JSON.stringify({ body: JSON.stringify(request) }),
      signal,
    }).then(async (response) => {
      const payload = (await response.json().catch(() => ({}))) as Record<string, unknown>
      if (!response.ok || payload.exc) {
        throw new Error(
          String(payload.message || payload.exception || `The AI request failed (${response.status}).`),
        )
      }
      return (payload.message || {}) as Record<string, unknown>
    }),

  auditTool: (values: { tool: string; file: string; approved: boolean; ok: boolean }) =>
    call('suite.suite_core.api.ai.audit_tool', {
      tool: values.tool,
      file: values.file,
      approved: values.approved ? 1 : 0,
      ok: values.ok ? 1 : 0,
    }) as Promise<void>,

  adminSettings: (values: {
    enabled: boolean
    gateway_url?: string
    gateway_key?: string
    model?: string
    allow_user_byok?: boolean
    mcp_enabled?: boolean
    monthly_budget_usd?: number
  }) => call('suite.suite_core.api.ai.admin_settings', {
    ...values,
    enabled: values.enabled ? 1 : 0,
    allow_user_byok: values.allow_user_byok === false ? 0 : 1,
    mcp_enabled: values.mcp_enabled === false ? 0 : 1,
  }) as Promise<AIStatus>,
}

export default ai
