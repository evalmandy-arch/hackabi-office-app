<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-surface-white">
    <div class="relative flex-1 overflow-hidden">
      <iframe
        v-if="editorSrc"
        ref="frameEl"
        class="h-full w-full border-0"
        title="OpenDocument editor"
        :sandbox="sandbox"
        :src="editorSrc"
        @load="onFrameLoad"
      />
      <div
        v-if="conflict"
        class="absolute inset-x-0 top-0 z-10 flex items-center justify-between gap-3 border-b border-outline-amber-1 bg-surface-amber-1 px-4 py-2 text-sm text-ink-amber-7"
      >
        <span>Someone else saved this document. Your edits are still here, but they cannot be written over theirs.</span>
        <Button variant="solid" @click="reload">Reload latest</Button>
      </div>
      <div
        v-if="loading"
        class="absolute inset-0 grid place-items-center bg-surface-white/80 text-sm text-ink-gray-6"
      >
        {{ loadingLabel }}
      </div>
      <div
        v-if="error"
        class="absolute inset-0 grid place-items-center bg-surface-white p-6 text-center"
      >
        <div class="max-w-md space-y-2">
          <div class="text-base font-medium text-ink-gray-9">This document could not be opened</div>
          <div class="text-sm text-ink-gray-6">{{ error }}</div>
          <Button variant="outline" @click="reload">Try again</Button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Button, call, toast } from 'frappe-ui'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

/**
 * DOCX documents opened with OpenDoc (the owned Rust/WASM engine, served as
 * static assets at /assets/suite/unified/opendoc/).
 *
 * The Vue host owns authentication and storage, exactly as with Casual Docs --
 * nothing about Drive permissions changes. The engine is owned: document bytes
 * go over `host.io.open`, saved bytes come back on `export-bytes` (the editor's
 * own save path) or on `execute('host.io.export')`, and both are POSTed to
 * `suite.drive.api.unified.save_docx` with the expected content hash.
 *
 * When mounted without `id`, this page is the app's File/landing page: the
 * engine boots to its File tab and the host provides the Drive document list,
 * so Drive remains the single source of truth.
 */

interface DocumentInfo {
  name: string
  file_name: string
  file_size: number
  content_hash: string
  modified: string
}

interface OpenDocExecuteResult {
  ok: boolean
  command: string
  revision: number | null
  value?: {
    intent: string
    format: string
    name: string
    mime: string
    bytes: Uint8Array | ArrayBuffer
    report: string
  }
  refusal?: { code: string; message: string }
}

interface OpenDocSession {
  ping(): { contract: number; ready: boolean; revision: number | null }
  execute(id: string, args?: readonly unknown[]): Promise<OpenDocExecuteResult>
  on(name: string, listener: (event: { detail: Record<string, unknown> }) => void): () => void
  /** Who this editor's person is, said once before a shared room is joined. */
  identify(identity: { id: string; name: string }): { ok: boolean; refusal?: { code: string; message: string } }
  /** Host-provided Drive file list for the engine File page (landing bridge). */
  setDriveFiles?(files: DriveEntry[]): void
  /** Engine asks the host to open/create a Drive document. */
  onDriveAction?(listener: (action: { type: string; id?: string; name?: string }) => void): () => void
}

interface DriveEntry {
  name: string
  file_name: string
  modified?: string
  file_size?: number
}

interface OpenDocWindow extends Window {
  opendoc?: OpenDocSession
  OPENDOC_COLLABORATION?: unknown
  __suiteDriveHost?: {
    setFiles(files: DriveEntry[]): void
    onOpen(cb: (entry: DriveEntry) => void): void
    onCreate(cb: () => void): void
  }
}

interface CollabVersion { id: string; revision: number; createdAt: number; author: { id: string; name: string }; name?: string; kind: string }
interface CollabWindow extends OpenDocWindow {
  OPENDOC_COLLABORATION?: {
    credentialsFor(args: { room: string }): Promise<{ grant: string }>
    createShare(args: { bytes: Uint8Array; name: string; format?: string }): Promise<{ room: string; documentUrl: string; revision: number }>
    snapshotFor(args: { minimumRevision: number }): Promise<{ bytes: Uint8Array; revision: number }>
    publishSnapshot(args: { revision: number; bytes: Uint8Array }): Promise<void>
    listVersions(args: { before?: string; limit: number }): Promise<{ versions: CollabVersion[]; more: boolean }>
    saveVersion(args: { revision: number; name?: string; bytes: Uint8Array }): Promise<{ id: string; revision: number }>
    versionBytes(args: { id: string }): Promise<{ bytes: Uint8Array; revision: number }>
  }
}

const router = useRouter()

function slugFor(name: string) {
  return String(name || '')
    .replace(/\.[^.]+$/, '')
    .replace(/[^a-zA-Z0-9._-]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60)
}

/**
 * The engine reads `globalThis.OPENDOC_COLLABORATION` on first Share. This
 * page hosts the collaboration service behind `/collab`.
 */
const collabProvider = (): NonNullable<CollabWindow['OPENDOC_COLLABORATION']> => ({
  async credentialsFor({ room }) {
    const match = /^(?:https?|wss?):\/\/[^/]+\/collab\/rooms\/([A-Za-z0-9_-]+)/i.exec(room)
    if (!match) throw new Error('Collaboration room has an unexpected URL.')
    const fileId = match[1]
    const response = await fetch(`/collab/rooms/${encodeURIComponent(fileId)}/grant`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'X-Frappe-CSRF-Token': (window as Window & { csrf_token?: string }).csrf_token || '' },
    })
    if (!response.ok) throw new Error(`Could not issue collaboration grant (${response.status}).`)
    return { grant: (await response.text()).trim() }
  },

  async createShare({ bytes, format, name }) {
    const params = new URLSearchParams({ file: String(props.id) })
    if (format) params.set('format', format)
    if (name) params.set('name', name)
    const response = await fetch(`/collab/api/shares?${params}`, {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/octet-stream',
        'X-Frappe-CSRF-Token': (window as Window & { csrf_token?: string }).csrf_token || '',
      },
      body: bytes.slice(),
    })
    if (!response.ok) {
      let message = `Could not create the collaboration link (${response.status}).`
      try {
        const payload = await response.json() as { error?: string }
        if (payload?.error) message = payload.error
      } catch { /* keep the generic message */ }
      throw new Error(message)
    }
    return (await response.json()) as { room: string; documentUrl: string; revision: number }
  },

  async snapshotFor({ minimumRevision }) {
    const response = await fetch(`/collab/api/shares/${encodeURIComponent(String(props.id))}/snapshot`, {
      credentials: 'include',
      headers: { Accept: 'application/json' },
      cache: 'no-store',
    })
    if (!response.ok) throw new Error(`Could not load the collaboration snapshot (${response.status}).`)
    const revision = Number(response.headers.get('X-Document-Revision'))
    if (Number.isFinite(revision) && revision < Number(minimumRevision)) {
      throw new Error('The shared checkpoint is behind; retry the join.')
    }
    const bytes = await response.arrayBuffer()
    return { bytes: new Uint8Array(bytes), revision: Number.isFinite(revision) ? revision : 0 }
  },

  async publishSnapshot({ revision, bytes }) {
    const response = await fetch(`/collab/api/shares/${encodeURIComponent(String(props.id))}/snapshot?revision=${encodeURIComponent(String(revision))}`, {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/octet-stream',
        'X-Frappe-CSRF-Token': (window as Window & { csrf_token?: string }).csrf_token || '',
      },
      body: bytes.slice(),
    })
    if (!response.ok) throw new Error(`Could not publish the collaboration checkpoint (${response.status}).`)
  },

  async listVersions({ before, limit }) {
    const params = new URLSearchParams()
    params.set('limit', String(limit))
    if (before) params.set('before', before)
    const response = await fetch(`/collab/api/shares/${encodeURIComponent(String(props.id))}/versions?${params}`, {
      credentials: 'include',
      cache: 'no-store',
    })
    if (!response.ok) throw new Error(`Could not list collaboration versions (${response.status}).`)
    return (await response.json()) as { versions: CollabVersion[]; more: boolean }
  },

  async saveVersion({ revision, name, bytes }) {
    const params = new URLSearchParams({ revision: String(revision) })
    if (name) params.set('name', name)
    const response = await fetch(`/collab/api/shares/${encodeURIComponent(String(props.id))}/versions?${params}`, {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/octet-stream',
        'X-Frappe-CSRF-Token': (window as Window & { csrf_token?: string }).csrf_token || '',
      },
      body: bytes.slice(),
    })
    if (!response.ok) throw new Error(`Could not save a collaboration version (${response.status}).`)
    return (await response.json()) as { id: string; revision: number }
  },

  async versionBytes({ id }) {
    const response = await fetch(`/collab/api/shares/${encodeURIComponent(String(props.id))}/versions/${encodeURIComponent(id)}`, {
      credentials: 'include',
      cache: 'no-store',
    })
    if (!response.ok) throw new Error(`Could not load that version (${response.status}).`)
    const revision = Number(response.headers.get('X-Document-Revision'))
    const bytes = await response.arrayBuffer()
    return { bytes: new Uint8Array(bytes), revision: Number.isFinite(revision) ? revision : 0 }
  },
})

/** Injects the provider into the frame as soon as it loads. */
function injectCollaboration() {
  const frame = frameEl.value
  if (!frame) return
  const win = frame.contentWindow as CollabWindow | null
  try {
    if (win && props.id) win.OPENDOC_COLLABORATION = collabProvider()
  } catch (cause) {
    console.warn('Could not inject the collaboration provider', cause)
  }
}

const props = defineProps<{ id?: string; slug?: string }>()

const isLanding = computed(() => !props.id)

const DOCX_MIME = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
const DOCX_FORMAT = 'org.openxmlformats.wordprocessingml.document'
const PDF_FORMAT = 'application.pdf'

const frameEl = ref<HTMLIFrameElement | null>(null)
const info = ref<DocumentInfo | null>(null)
const loading = ref(true)
const saving = ref(false)
const dirty = ref(false)
const ready = ref(false)
const error = ref('')
const conflict = ref(false)

let session: OpenDocSession | null = null
let unsubscribers: Array<() => void> = []
let revision = ''
const identity = ref<{ id: string; name: string } | null>(null)
let identifyTimer: number | null = null

// The frame gets the host-I/O contract and no more than editing needs: scripts
// and same-origin access, and NOT downloads or popups. The engine's own chrome
// keeps every band including File: that page is where Settings, Properties,
// Print and Export live, the same place Present puts them.
const sandbox = 'allow-scripts allow-same-origin'
const ENGINE_ROOT = '/assets/suite/unified/opendoc'
const editorSrc = ref('')
const bootProgress = ref('')

const loadingLabel = computed(() =>
  bootProgress.value ? `Starting the editor -- ${bootProgress.value}` : (isLanding.value ? 'Starting Writer...' : 'Opening document...'),
)

async function resolveEngineSrc(promisesIdentity: boolean, landing: boolean): Promise<string> {
  let query = '?mode=owner&chrome=-brand&hostIo=1&hostOrigin='
    + encodeURIComponent(window.location.origin)
  if (promisesIdentity) query += '&awaitIdentity=1'
  // `blank=1`: a landing boot has no document to open. Without it the engine
  // falls back to its demo `sample.docx`, which this deployment does not ship,
  // and the failed fetch is a 404 on every visit to the app entry.
  if (landing) query += '&start=file&suiteLanding=1&blank=1'
  try {
    const response = await fetch(`${ENGINE_ROOT}/current.json`, { cache: 'no-store' })
    if (response.ok) {
      const manifest = (await response.json()) as { build?: unknown }
      const build = typeof manifest.build === 'string' ? manifest.build : ''
      if (/^[0-9a-z]{6,64}$/i.test(build)) return `${ENGINE_ROOT}/${build}/editor.html${query}`
    }
  } catch {
    // fall through to unversioned path
  }
  return `${ENGINE_ROOT}/editor.html${query}`
}

async function loadIdentity(): Promise<{ id: string; name: string } | null> {
  if (!props.id) return null
  try {
    const response = await fetch(
      `/api/method/suite.drive.api.unified.collab_access?file=${encodeURIComponent(props.id)}`,
      { credentials: 'include', headers: { Accept: 'application/json' }, cache: 'no-store' },
    )
    if (!response.ok) return null
    const payload = (await response.json()) as { message?: { user?: string; full_name?: string } }
    const user = payload.message?.user
    if (!user) return null
    return { id: user, name: payload.message?.full_name || user }
  } catch {
    return null
  }
}

function saveErrorMessage(payload: Record<string, unknown>, status: number): string {
  const raw = payload._server_messages || payload.exception
  if (typeof raw === 'string' && raw.trim().startsWith('[')) {
    try {
      const [first] = JSON.parse(raw) as string[]
      const parsed = JSON.parse(first) as { message?: string }
      if (parsed.message) return parsed.message.replace(/<[^>]+>/g, '')
    } catch {
      // fall through
    }
  }
  if (payload.exc_type === 'PermissionError') {
    return 'You do not have permission to change this file.'
  }
  return `The document could not be saved (${status}).`
}

async function refreshInfo(): Promise<void> {
  if (!props.id) return
  try {
    info.value = await call('suite.drive.api.unified.document_info', { file: props.id })
  } catch {
    // stale header is not fatal
  }
}

const PDF_MIME = 'application/pdf'

async function writePdf(bytes: Uint8Array): Promise<void> {
  const form = new FormData()
  form.append('document', new Blob([bytes.slice()], { type: PDF_MIME }), 'export.pdf')

  const response = await fetch(
    `/api/method/suite.drive.api.unified.save_pdf?file=${encodeURIComponent(props.id!)}`,
    {
      method: 'POST',
      credentials: 'include',
      headers: { 'X-Frappe-CSRF-Token': (window as Window & { csrf_token?: string }).csrf_token || '' },
      body: form,
    },
  )

  const payload = (await response.json().catch(() => ({}))) as Record<string, unknown>
  if (!response.ok || payload.exc) {
    throw new Error(saveErrorMessage(payload, response.status))
  }
  const result = (payload.message || {}) as { file_name?: string }
  toast.success(`Saved ${result.file_name || 'PDF'} in Drive`)
}

async function writeBytes(bytes: Uint8Array, format?: string): Promise<void> {
  if (!props.id) throw new Error('No document is open.')
  if (format && format !== DOCX_FORMAT) {
    throw new Error(
      'The editor exported this document as JSON rather than DOCX, so nothing was saved. '
      + 'Reopen the document and try again.',
    )
  }
  const form = new FormData()
  form.append('document', new Blob([bytes.slice()], { type: DOCX_MIME }), info.value?.file_name || 'document.docx')

  const params = new URLSearchParams({ file: props.id })
  if (revision) params.set('expected_content_hash', revision)

  const response = await fetch(`/api/method/suite.drive.api.unified.save_docx?${params}`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'X-Frappe-CSRF-Token': (window as Window & { csrf_token?: string }).csrf_token || '' },
    body: form,
  })

  const payload = (await response.json().catch(() => ({}))) as Record<string, unknown>
  if (!response.ok || payload.exc) {
    throw new Error(saveErrorMessage(payload, response.status))
  }

  const result = (payload.message || {}) as { content_hash?: string }
  revision = result.content_hash || ''
  dirty.value = false
  conflict.value = false
  await refreshInfo()
}

async function onExportBytes(event: { detail: Record<string, unknown> }) {
  if (saving.value || conflict.value || !props.id) return
  saving.value = true
  try {
    const bytes = event.detail?.bytes
    if (!bytes) throw new Error('The editor produced no bytes to save.')
    const format = event.detail?.format
    const buffer = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes as ArrayBuffer)
    if (format === PDF_FORMAT) {
      await writePdf(buffer)
      return
    }
    await writeBytes(buffer, typeof format === 'string' ? format : undefined)
  } catch (cause) {
    const message = cause instanceof Error ? cause.message : 'The document could not be saved.'
    if (/changed on the server/i.test(message)) {
      conflict.value = true
      return
    }
    toast.error(message)
  } finally {
    saving.value = false
  }
}

async function readDocument(): Promise<ArrayBuffer> {
  const response = await fetch(
    `/api/method/suite.drive.api.files.get_file_content?entity_name=${encodeURIComponent(props.id!)}&trigger_download=0`,
    { credentials: 'include', headers: { Accept: 'application/octet-stream' }, cache: 'no-store' },
  )
  if (!response.ok) {
    throw new Error(`Could not fetch the document (${response.status})`)
  }
  return response.arrayBuffer()
}

function frameState(): 'booting' | 'ready' | 'failed' {
  const root = frameEl.value?.contentDocument?.documentElement
  if (!root) return 'booting'
  if (root.classList.contains('engine-ready')) return 'ready'
  if (root.classList.contains('engine-failed')) return 'failed'
  return 'booting'
}

function frameFailure(): string {
  const detail = frameEl.value?.contentDocument?.getElementById('bootFailureDetail')?.textContent?.trim()
  return detail || 'The editor engine could not start.'
}

async function waitForEngine(timeoutMs = 180000): Promise<OpenDocSession> {
  const started = Date.now()
  for (;;) {
    if (frameState() === 'failed') throw new Error(frameFailure())
    const candidate = (frameEl.value?.contentWindow as OpenDocWindow | null)?.opendoc
    if (frameState() === 'ready' && candidate) return candidate
    if (Date.now() - started > timeoutMs) {
      throw new Error(
        'The editor engine did not finish starting. The first load downloads about 13 MB, '
        + 'so check the connection and try again.',
      )
    }
    bootProgress.value = frameEl.value?.contentDocument?.getElementById('bootPercent')?.textContent?.trim() || ''
    await new Promise((resolve) => setTimeout(resolve, 200))
  }
}

async function waitForDocument(live: OpenDocSession, timeoutMs = 60000): Promise<void> {
  const started = Date.now()
  for (;;) {
    if (frameState() === 'failed') throw new Error(frameFailure())
    const pinged = (() => {
      try {
        return live.ping()
      } catch {
        return null
      }
    })()
    if (pinged?.ready) return
    if (Date.now() - started > timeoutMs) {
      throw new Error('The document reached the editor but it did not finish opening.')
    }
    await new Promise((resolve) => setTimeout(resolve, 200))
  }
}

function intoFrame(bytes: Uint8Array): Uint8Array {
  const copy = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer
  const ctor = (frameEl.value?.contentWindow as unknown as { Uint8Array?: Uint8ArrayConstructor } | null)?.Uint8Array
  return ctor ? new ctor(copy) : new Uint8Array(copy)
}

async function listDriveFiles(): Promise<DriveEntry[]> {
  try {
    const result = await call('suite.drive.api.office.list_files', { kind: 'word', limit: 200 })
    return Array.isArray(result) ? result as DriveEntry[] : []
  } catch {
    return []
  }
}

let driveBridgeObserver: MutationObserver | null = null

async function pushDriveFilesToFrame() {
  const win = frameEl.value?.contentWindow as OpenDocWindow | null
  if (!win) return
  const files = await listDriveFiles()
  try {
    ;(win as any).__suiteDriveFiles = files
    if (typeof session?.setDriveFiles === 'function') {
      session.setDriveFiles(files)
    } else if (win.__suiteDriveHost && typeof (win.__suiteDriveHost as any).setFiles === 'function') {
      ;(win.__suiteDriveHost as any).setFiles(files)
    }
    win.dispatchEvent(new CustomEvent('suite-drive-files', { detail: files }))
  } catch {
    // ignore
  }
  if (isLanding.value) renderDrivePaneInFrame()
}

function openDriveEntry(entry: DriveEntry | { id?: string; name?: string; file_name?: string }) {
  const id = (entry as any).name || (entry as any).id
  if (!id) return
  const fileName = (entry as any).file_name || ''
  router.push({ name: 'writer-docx', params: { id, slug: slugFor(fileName) } })
}

async function createDriveDocument() {
  try {
    const result = await call('suite.drive.api.office.create', { kind: 'docx' }) as any
    if (result?.name) {
      router.push({ name: 'writer-docx', params: { id: result.name, slug: slugFor(result.file_name || '') } })
    } else if (result?.url) {
      window.location.assign(result.url)
    }
  } catch (cause) {
    toast.error(cause instanceof Error ? cause.message : 'Could not create the document.')
  }
}

function renderDrivePaneInFrame() {
  const win = frameEl.value?.contentWindow as any
  const doc = frameEl.value?.contentDocument
  if (!win || !doc) return
  try {
    const detail = doc.getElementById('filePageDetail')
    if (!detail) return
    let host = doc.getElementById('suite-drive-section') as HTMLElement | null
    if (!host) {
      host = doc.createElement('section')
      host.id = 'suite-drive-section'
      host.style.marginTop = '24px'
      host.style.maxWidth = '760px'

      const header = doc.createElement('div')
      header.style.display = 'flex'
      header.style.alignItems = 'center'
      header.style.justifyContent = 'space-between'
      header.style.gap = '12px'
      header.style.marginBottom = '8px'

      const h = doc.createElement('h3')
      h.textContent = 'Drive documents'
      h.style.margin = '0'
      h.style.fontSize = '14px'
      h.style.fontWeight = '600'

      const newBtn = doc.createElement('button')
      newBtn.type = 'button'
      newBtn.textContent = 'New document'
      newBtn.style.padding = '8px 12px'
      newBtn.style.border = '1px solid var(--color-border, #e5e7eb)'
      newBtn.style.borderRadius = '8px'
      newBtn.style.background = 'var(--color-surface, #fff)'
      newBtn.style.cursor = 'pointer'
      newBtn.style.font = 'inherit'
      newBtn.addEventListener('click', () => { void createDriveDocument() })

      header.append(h, newBtn)

      const list = doc.createElement('div')
      list.id = 'suite-drive-list'
      list.style.display = 'grid'
      list.style.gap = '6px'
      host.append(header, list)
      detail.insertBefore(host, detail.firstChild)
    }

    // On landing (no doc open) keep File page visible and hide "Back to document"
    // which would reveal an empty editor state.
    if (isLanding.value) {
      const back = doc.getElementById('filePageBack') as HTMLElement | null
      if (back) back.style.display = 'none'
    }

    const list = doc.getElementById('suite-drive-list')
    if (!list) return
    const files: DriveEntry[] = Array.isArray(win.__suiteDriveFiles) ? win.__suiteDriveFiles : []
    list.replaceChildren()
    if (!files.length) {
      const empty = doc.createElement('div')
      empty.textContent = 'No Word documents in Drive yet. Create one to get started.'
      empty.style.color = 'var(--color-text-secondary, #666)'
      empty.style.fontSize = '13px'
      empty.style.padding = '8px 0'
      list.appendChild(empty)
      return
    }
    for (const file of files) {
      const btn = doc.createElement('button')
      btn.type = 'button'
      btn.textContent = file.file_name || (file as any).name || 'Untitled'
      btn.style.display = 'block'
      btn.style.width = '100%'
      btn.style.textAlign = 'left'
      btn.style.padding = '10px 12px'
      btn.style.border = '1px solid var(--color-border, #e5e7eb)'
      btn.style.borderRadius = '8px'
      btn.style.background = 'var(--color-surface, #fff)'
      btn.style.cursor = 'pointer'
      btn.style.font = 'inherit'
      btn.addEventListener('click', () => openDriveEntry(file))
      list.appendChild(btn)
    }
  } catch {
    // best-effort DOM injection
  }
}

function installDriveBridge() {
  const win = frameEl.value?.contentWindow as any
  if (!win) return
  try {
    win.__suiteDriveOpen = (entry: any) => openDriveEntry(entry)
    win.__suiteDriveCreate = () => { void createDriveDocument() }
    win.__suiteDriveHost = {
      setFiles(files: DriveEntry[]) { win.__suiteDriveFiles = files; renderDrivePaneInFrame() },
      onOpen: (cb: any) => { win.__suiteDriveOpen = cb },
      onCreate: (cb: any) => { win.__suiteDriveCreate = cb },
      refresh: () => { void pushDriveFilesToFrame() },
    }

    win.addEventListener('suite-drive-open', (e: any) => { if (e?.detail) openDriveEntry(e.detail) })
    win.addEventListener('suite-drive-create', () => { void createDriveDocument() })
    win.addEventListener('suite-drive-files', () => renderDrivePaneInFrame())

    if (typeof session?.onDriveAction === 'function') {
      unsubscribers.push(session.onDriveAction((action: any) => {
        if (action.type === 'open' && action.id) openDriveEntry({ name: action.id, file_name: action.name || '' })
        else if (action.type === 'create') void createDriveDocument()
      }))
    }

    // Re-render injected Drive list when the engine re-renders its File pane.
    const doc = frameEl.value?.contentDocument
    const detail = doc?.getElementById('filePageDetail')
    if (detail && !driveBridgeObserver) {
      driveBridgeObserver = new MutationObserver(() => {
        if (!doc?.getElementById('suite-drive-section')) renderDrivePaneInFrame()
        else {
          // keep list fresh if files changed marker missing; lightweight
          const list = doc.getElementById('suite-drive-list')
          if (list && !list.childElementCount && Array.isArray(win.__suiteDriveFiles) && win.__suiteDriveFiles.length) {
            renderDrivePaneInFrame()
          }
        }
      })
      driveBridgeObserver.observe(detail, { childList: true, subtree: false })
    }
  } catch {
    // ignore
  }
}

function showEngineFilePage() {
  const doc = frameEl.value?.contentDocument
  if (!doc) return
  try {
    const tab = doc.getElementById('tabFile') as HTMLButtonElement | null
    if (tab) tab.click()
    // A landing has no document behind the page: going back would reveal an
    // empty editor that Drive never stored, so the back control hides.
    const back = doc.getElementById('filePageBack') as HTMLElement | null
    if (back) back.style.display = 'none'
  } catch {
    // ignore
  }
}

async function openLanding() {
  loading.value = true
  error.value = ''
  dirty.value = false
  ready.value = false
  conflict.value = false
  bootProgress.value = ''
  revision = ''
  identity.value = null

  try {
    editorSrc.value = await resolveEngineSrc(false, true)
    session = await waitForEngine()
    installDriveBridge()
    await pushDriveFilesToFrame()

    // Show the engine's File page as the landing surface.
    try {
      const win = frameEl.value?.contentWindow as any
      if (typeof win?.__suiteShowFilePage === 'function') win.__suiteShowFilePage()
      else if (typeof session?.execute === 'function') {
        await session.execute('ui.file', []).catch(() => {})
      }
    } catch {
      // best-effort
    }
    showEngineFilePage()
    // Re-apply after a tick in case chrome finishes initializing late.
    setTimeout(() => { showEngineFilePage(); renderDrivePaneInFrame() }, 150)
    setTimeout(() => { showEngineFilePage(); renderDrivePaneInFrame() }, 600)

    ready.value = true
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Unable to start Writer'
  } finally {
    loading.value = false
  }
}

async function open() {
  if (!props.id) {
    await openLanding()
    return
  }
  loading.value = true
  error.value = ''
  dirty.value = false
  ready.value = false
  conflict.value = false
  bootProgress.value = ''
  revision = ''
  identity.value = null

  try {
    const [documentInfo, who] = await Promise.all([
      call('suite.drive.api.unified.document_info', { file: props.id }),
      loadIdentity(),
    ])
    info.value = documentInfo
    identity.value = who
    revision = info.value?.content_hash || ''

    const bytes = new Uint8Array(await readDocument())
    const src = await resolveEngineSrc(Boolean(who), false)
    editorSrc.value = src
    session = await waitForEngine()

    const opened = await session.execute('host.io.open', [
      intoFrame(bytes),
      info.value?.file_name || 'document.docx',
    ])
    if (!opened.ok) {
      throw new Error(opened.refusal?.message || 'The document could not be opened in the editor.')
    }
    await waitForDocument(session)

    unsubscribers.push(
      session.on('change', ({ detail }) => {
        dirty.value = Boolean(detail?.dirty)
      }),
      session.on('export-bytes', (event) => {
        void onExportBytes(event)
      }),
    )

    ready.value = true
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Unable to open this document'
  } finally {
    loading.value = false
  }
}

function onFrameLoad() {
  const win = frameEl.value?.contentWindow
  if (!win || win.location.href === 'about:blank') return
  injectCollaboration()
  identifyFrame()
  if (isLanding.value) {
    installDriveBridge()
    void pushDriveFilesToFrame()
  }
}

function identifyFrame() {
  if (identifyTimer !== null) {
    window.clearInterval(identifyTimer)
    identifyTimer = null
  }
  const who = identity.value
  if (!who) return
  const apply = (): boolean => {
    const api = (frameEl.value?.contentWindow as OpenDocWindow | null)?.opendoc
    if (!api || typeof api.identify !== 'function') return false
    const result = api.identify(who)
    if (!result.ok) console.warn('The editor refused the host identity', result.refusal?.code)
    return true
  }
  if (apply()) return
  const started = Date.now()
  identifyTimer = window.setInterval(() => {
    if (apply() || Date.now() - started > 9000) {
      window.clearInterval(identifyTimer as number)
      identifyTimer = null
    }
  }, 50)
}

let reloading = false

function reload() {
  reloading = true
  window.location.reload()
}

function warnBeforeUnload(event: BeforeUnloadEvent) {
  if (!dirty.value || reloading) return
  event.preventDefault()
  event.returnValue = ''
}

onMounted(() => {
  window.addEventListener('beforeunload', warnBeforeUnload)
  void open()
})

onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', warnBeforeUnload)
  if (identifyTimer !== null) window.clearInterval(identifyTimer)
  identifyTimer = null
  if (driveBridgeObserver) {
    try { driveBridgeObserver.disconnect() } catch {}
    driveBridgeObserver = null
  }
  for (const unsubscribe of unsubscribers) unsubscribe()
  unsubscribers = []
  session = null
})
</script>
