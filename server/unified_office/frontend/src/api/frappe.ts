const base = (import.meta.env.VITE_FRAPPE_BASE_URL || '').replace(/\/$/, '')

export interface OfficeDocument {
  name: string
  title: string
  document_type: 'rich' | 'sheet' | 'canvas'
  content_json?: string
  content_html?: string
  modified?: string
}

async function call<T>(method: string, args: Record<string, unknown> = {}): Promise<T> {
  const csrf = (window as Window & { frappe?: { csrf_token?: string } }).frappe?.csrf_token || ''
  const response = await fetch(`${base}/api/method/${method}`, {
    method: 'POST', credentials: 'include',
    headers: { 'Content-Type': 'application/json', 'Accept': 'application/json', ...(csrf ? { 'X-Frappe-CSRF-Token': csrf } : {}) },
    body: JSON.stringify(args)
  })
  if (!response.ok) throw new Error(`Frappe API ${method}: ${response.status} ${response.statusText}`)
  const payload = await response.json()
  if (payload.exc) throw new Error(payload._server_messages || 'Frappe request failed')
  return payload.message as T
}

export const frappeApi = {
  bootstrap: () => call<{ user: string; full_name: string; app_name: string }>('unified_office.api.get_bootstrap'),
  listDocuments: () => call<OfficeDocument[]>('unified_office.api.list_documents'),
  getDocument: (name: string) => call<OfficeDocument>('unified_office.api.get_document', { name }),
  createDocument: (title: string, document_type: OfficeDocument['document_type']) => call<OfficeDocument>('unified_office.api.create_document', { title, document_type }),
  saveDocument: (name: string, content_json: string, content_html = '') => call<OfficeDocument>('unified_office.api.save_document', { name, content_json, content_html })
}
