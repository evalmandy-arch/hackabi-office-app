/**
 * The Suite page's half of Flow's editor document tools.
 *
 * Flow's launcher panel is mounted in this page, beside the editor iframe. The
 * server-side Flow tools `read_open_document` / `edit_open_document` publish a
 * realtime event with a result token; this bridge asks the mounted editor host
 * for the open document's identity/content (or applies an approved edit through
 * the editor's own write path) and posts the result back to Frappe.
 */
import { getSuiteSocket } from '@/realtime'

export interface FlowOpenDocumentInfo {
  editor: 'writer' | 'present' | 'sheets' | 'pdf' | string
  id: string
  name: string
  canWrite: boolean
}

export interface FlowDocumentContent {
  title?: string
  text?: string
  truncated?: boolean
}

export interface FlowEditorProvider {
  info: () => FlowOpenDocumentInfo
  read: (request?: { max_chars?: number }) => Promise<FlowDocumentContent>
  write: (action: 'insert' | 'replace', text: string) => Promise<{ ok: boolean; message?: string }>
}

let active: FlowEditorProvider | null = null
let started = false

export function registerFlowEditor(provider: FlowEditorProvider): () => void {
  ensureFlowEditorBridge()
  active = provider
  return () => {
    if (active === provider) active = null
  }
}

export function ensureFlowEditorBridge(): void {
  if (started) return
  started = true
  const socket = getSuiteSocket()
  socket.on('ho_tenant:flow_read_open_document', (message: unknown) => {
    void handleRead(message)
  })
  socket.on('ho_tenant:flow_edit_open_document', (message: unknown) => {
    void handleEdit(message)
  })
}

function errorMessage(cause: unknown, fallback: string): string {
  return cause instanceof Error && cause.message ? cause.message : fallback
}

function metaPayload(info: FlowOpenDocumentInfo, content?: FlowDocumentContent) {
  return {
    editor: info.editor,
    file_id: info.id,
    file_name: info.name || content?.title || '',
    can_write: Boolean(info.canWrite),
    ...(content?.title ? { title: content.title } : {}),
  }
}

async function respond(
  session: string,
  token: string,
  result: Record<string, unknown> | null,
  error: string | null,
): Promise<void> {
  try {
    const form = new URLSearchParams()
    form.set('session', session)
    form.set('token', token)
    if (error) form.set('error', error)
    else if (result !== null) form.set('result', JSON.stringify(result))
    const response = await fetch('/api/method/ho_tenant.flow_editor.tool_result', {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
        Accept: 'application/json',
        'X-Frappe-CSRF-Token': (window as Window & { csrf_token?: string }).csrf_token || '',
      },
      body: form.toString(),
    })
    if (!response.ok) {
      console.warn('[flow-bridge] could not deliver tool result', response.status)
    }
  } catch (cause) {
    console.warn('[flow-bridge] could not deliver tool result', cause)
  }
}

function messageFields(message: unknown): { session: string; token: string; data: Record<string, unknown> } {
  const data = (message || {}) as Record<string, unknown>
  return {
    session: String(data.session || ''),
    token: String(data.token || ''),
    data,
  }
}

/** Give a real editor tab a head start before a non-editor tab reports "none". */
function wait(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms))
}

async function handleRead(message: unknown): Promise<void> {
  const { session, token, data } = messageFields(message)
  if (!session || !token) return
  let provider = active
  if (!provider) {
    // Another tab (or device) with the editor open may be answering; give it
    // time before a non-editor tab reports that there is nothing open here.
    await wait(2500)
    if (active) return
    await respond(
      session,
      token,
      null,
      'No document editor is open in this tab. Open a file in Writer, Sheets or Slides first.',
    )
    return
  }
  let info = provider.info()
  if (!info.id) {
    await wait(2500)
    provider = active || provider
    info = provider.info()
    if (!info.id) {
      await respond(session, token, null, 'No document is open in this tab. Open a file in Writer, Sheets or Slides first.')
      return
    }
  }
  try {
    const maxChars = Math.max(1000, Math.min(Number(data.max_chars) || 12000, 50000))
    let content: FlowDocumentContent = {}
    let readError = ''
    try {
      content = (await provider.read({ max_chars: maxChars })) || {}
    } catch (cause) {
      readError = errorMessage(cause, 'The open document could not be read.')
    }
    const rawText = String(content.text || '')
    const payload: Record<string, unknown> = {
      ok: !readError,
      document: metaPayload(info, content),
      max_chars: maxChars,
    }
    if (rawText) payload.text = rawText.slice(0, maxChars)
    if (content.truncated || rawText.length > maxChars) payload.truncated = true
    if (readError) {
      payload.note = readError
      payload.error = readError
    }
    await respond(session, token, payload, null)
  } catch (cause) {
    await respond(session, token, null, errorMessage(cause, 'The open document could not be read.'))
  }
}

async function handleEdit(message: unknown): Promise<void> {
  const { session, token, data } = messageFields(message)
  if (!session || !token) return
  let provider = active
  if (!provider) {
    await wait(2500)
    if (active) return
    await respond(session, token, null, 'No document editor is open in this tab.')
    return
  }
  let info = provider.info()
  if (!info.id) {
    await wait(2500)
    provider = active || provider
    info = provider.info()
    if (!info.id) {
      await respond(session, token, null, 'No document is open in this tab.')
      return
    }
  }
  const action = data.action === 'replace' ? 'replace' : data.action === 'insert' ? 'insert' : ''
  const text = String(data.text || '')
  if (!action) {
    await respond(session, token, null, 'Unknown edit action.')
    return
  }
  if (!text.trim()) {
    await respond(session, token, null, 'There is no text to apply.')
    return
  }
  try {
    const result = (await provider.write(action, text)) || { ok: false }
    await respond(
      session,
      token,
      {
        ok: Boolean(result.ok),
        action,
        message: result.message || '',
        document: metaPayload(info),
      },
      null,
    )
  } catch (cause) {
    await respond(session, token, null, errorMessage(cause, 'The edit could not be applied.'))
  }
}
