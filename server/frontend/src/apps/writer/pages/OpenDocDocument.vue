<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-surface-white">
    <div class="flex items-center justify-between border-b px-4 py-2">
      <div class="min-w-0">
        <div class="truncate text-sm font-medium text-ink-gray-9">
          {{ title || 'Document' }}
        </div>
        <div class="text-xs text-ink-gray-5">
          {{ statusText }}
        </div>
      </div>
      <div class="flex items-center gap-2">
        <span v-if="dirty" class="text-xs text-ink-gray-5">Unsaved changes</span>
        <Button v-if="ready" variant="solid" :loading="saving" :disabled="conflict" @click="save">
          Save
        </Button>
      </div>
    </div>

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

/**
 * DOCX documents opened with OpenDoc (the owned Rust/WASM engine, served as
 * static assets at /assets/suite/unified/opendoc/).
 *
 * The Vue host owns authentication and storage, exactly as with Casual Docs —
 * nothing about Drive permissions changes. What changed is the engine, and it
 * arrived with the host-I/O bridge built in (see `patches/opendoc/README.md`):
 * the document bytes go over `host.io.open`, the saved bytes come back on
 * `export-bytes` (the editor's own save path) or on `execute('host.io.export')`
 * (this page's Save button), and both are POSTed to
 * `suite.drive.api.unified.save_docx` with the expected content hash — the
 * optimistic concurrency check.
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
}

interface OpenDocWindow extends Window {
  opendoc?: OpenDocSession
  OPENDOC_COLLABORATION?: unknown
}

interface CollabVersion { id: string; revision: number; createdAt: number; author: { id: string; name: string }; name?: string; kind: string }
interface CollabWindow extends OpenDocWindow {
  OPENDOC_COLLABORATION?: {
    credentialsFor(args: { room: string }): Promise<{ grant: string }>
    createShare(args: { bytes: Uint8Array; name: string }): Promise<{ room: string; documentUrl: string; revision: number }>
    snapshotFor(args: { minimumRevision: number }): Promise<{ bytes: Uint8Array; revision: number }>
    publishSnapshot(args: { revision: number; bytes: Uint8Array }): Promise<void>
    listVersions(args: { before?: string; limit: number }): Promise<{ versions: CollabVersion[]; more: boolean }>
    saveVersion(args: { revision: number; name?: string; bytes: Uint8Array }): Promise<{ id: string; revision: number }>
    versionBytes(args: { id: string }): Promise<{ bytes: Uint8Array; revision: number }>
  }
}

/**
 * The engine reads `globalThis.OPENDOC_COLLABORATION` on first Share. This
 * page hosts the collaboration service behind `/collab` (see the
 * `suite-addons` compose and services/opendoc-share): it authenticates every
 * call with the session cookie and decides permissions against the Drive
 * file, exactly the same permission model as `save_docx`.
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

  async createShare({ bytes }) {
    const response = await fetch(`/collab/api/shares?file=${encodeURIComponent(String(props.id))}`, {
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

/** Injects the provider into the frame as soon as it loads. Idempotent. */
function injectCollaboration() {
  const frame = frameEl.value
  if (!frame) return
  const win = frame.contentWindow as CollabWindow | null
  if (!win || win.OPENDOC_COLLABORATION) return
  try {
    win.OPENDOC_COLLABORATION = collabProvider()
  } catch (cause) {
    // Collab is optional — the document still opens when unavailable.
    console.warn('Could not inject the collaboration provider', cause)
  }
}

const props = defineProps<{ id: string; slug?: string }>()

const DOCX_MIME = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'

const frameEl = ref<HTMLIFrameElement | null>(null)
const info = ref<DocumentInfo | null>(null)
const loading = ref(true)
const saving = ref(false)
const dirty = ref(false)
const ready = ref(false)
const error = ref('')
/** The file moved on the server; nothing may be written until it is reloaded. */
const conflict = ref(false)

let session: OpenDocSession | null = null
let unsubscribers: Array<() => void> = []
let revision = ''

// The frame gets the host-I/O contract and no more than editing needs: scripts
// and same-origin access, and NOT downloads or popups. Suite's Save is the only
// save surface there is (`?chrome=-brand,-band.file`).
const sandbox = 'allow-scripts allow-same-origin'
const ENGINE_ROOT = '/assets/suite/unified/opendoc'
const editorSrc = ref('')
/** The engine's own download percentage, shown while the frame boots. */
const bootProgress = ref('')

const loadingLabel = computed(() =>
  bootProgress.value ? `Starting the editor · ${bootProgress.value}` : 'Opening document…',
)

/**
 * Which engine build to mount, from `current.json`.
 *
 * Two things here are load-bearing:
 *
 * `mode=owner` — `host.io.open` requires the `open` capability, and the `edit`
 * role does not grant it (`capabilities.mjs`: `edit` is save/download/print/
 * edit/comment/autosave; only `owner` and `standalone` hold the full set). A
 * page opened with `mode=edit` refuses `host.io.open` with `capability-withheld`
 * and no document can ever reach the editor. `chrome=-brand,-band.file` still
 * withholds the parts of `owner` this page composes away.
 *
 * The build id in the path — a fixed path cannot be repaired once a browser has
 * cached it. The first deploy served `src/*.mjs` as `application/octet-stream`;
 * after nginx was fixed, every cached entry kept answering from a stored response
 * with its old Content-Type, so the module graph stayed rejected in every
 * profile that had visited the bad build. A new build is a new URL, and
 * `no-store` makes the build itself current.
 */
async function resolveEngineSrc(): Promise<string> {
  const query = '?mode=owner&chrome=-brand,-band.file&hostIo=1&hostOrigin='
    + encodeURIComponent(window.location.origin)
  try {
    const response = await fetch(`${ENGINE_ROOT}/current.json`, { cache: 'no-store' })
    if (response.ok) {
      const manifest = (await response.json()) as { build?: unknown }
      const build = typeof manifest.build === 'string' ? manifest.build : ''
      if (/^[0-9a-z]{6,64}$/i.test(build)) return `${ENGINE_ROOT}/${build}/editor.html${query}`
    }
  } catch {
    // A missing manifest must not block the editor: fall through to the
    // unversioned path, which is what older deploys served.
  }
  return `${ENGINE_ROOT}/editor.html${query}`
}

const title = computed(() => info.value?.file_name?.replace(/\.docx$/i, '') || '')
const statusText = computed(() => {
  if (error.value) return 'Not available'
  if (loading.value) return 'Loading'
  return `DOCX · ${Math.round((info.value?.file_size || 0) / 1024)} KB`
})

/** Frappe wraps thrown messages in `_server_messages` (a JSON string of JSON strings). */
function saveErrorMessage(payload: Record<string, unknown>, status: number): string {
  const raw = payload._server_messages || payload.exception
  if (typeof raw === 'string' && raw.trim().startsWith('[')) {
    try {
      const [first] = JSON.parse(raw) as string[]
      const parsed = JSON.parse(first) as { message?: string }
      if (parsed.message) return parsed.message.replace(/<[^>]+>/g, '')
    } catch {
      // fall through to the generic message
    }
  }
  if (payload.exc_type === 'PermissionError') {
    return 'You do not have permission to change this file.'
  }
  return `The document could not be saved (${status}).`
}

/** Re-read size/hash after a save so the header is not stale. Never fatal. */
async function refreshInfo(): Promise<void> {
  try {
    info.value = await call('suite.drive.api.unified.document_info', { file: props.id })
  } catch {
    // The save already succeeded; a stale header is not worth an error banner.
  }
}

/** POST the bytes to Drive. The one write path, both Save buttons route here. */
async function writeBytes(bytes: Uint8Array): Promise<void> {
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

/** The Suite-side Save button: ask the editor for the bytes, then store them. */
async function save() {
  if (!session || saving.value || conflict.value) return
  saving.value = true
  try {
    const result = await session.execute('host.io.export', [])
    if (!result.ok || !result.value?.bytes) {
      throw new Error(result.refusal?.message || 'The document could not be exported.')
    }
    const bytes = result.value.bytes instanceof Uint8Array
      ? result.value.bytes
      : new Uint8Array(result.value.bytes)
    await writeBytes(bytes)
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

/**
 * The editor's own save path (Cmd/Ctrl+S) — with `?hostIo=1` its bytes are not
 * downloaded, they come to us on this event.
 */
async function onExportBytes(event: { detail: Record<string, unknown> }) {
  if (saving.value || conflict.value) return
  saving.value = true
  try {
    const bytes = event.detail?.bytes
    if (!bytes) throw new Error('The editor produced no bytes to save.')
    await writeBytes(bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes as ArrayBuffer))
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

/** Frappe wraps document bytes: `get_file_content` with `no-store`. */
async function readDocument(): Promise<ArrayBuffer> {
  const response = await fetch(
    `/api/method/suite.drive.api.files.get_file_content?entity_name=${encodeURIComponent(props.id)}&trigger_download=0`,
    { credentials: 'include', headers: { Accept: 'application/octet-stream' }, cache: 'no-store' },
  )
  if (!response.ok) {
    throw new Error(`Could not fetch the document (${response.status})`)
  }
  return response.arrayBuffer()
}

/** The frame's boot state, from the engine's own contract (`engine_boot.mjs`). */
function frameState(): 'booting' | 'ready' | 'failed' {
  // `contentDocument` is non-null as soon as the iframe element exists, but its
  // `documentElement` is null until the very first parse — and this is polled
  // from the moment the frame mounts, so "no root yet" is the normal first tick,
  // not an error.
  const root = frameEl.value?.contentDocument?.documentElement
  if (!root) return 'booting'
  if (root.classList.contains('engine-ready')) return 'ready'
  if (root.classList.contains('engine-failed')) return 'failed'
  return 'booting'
}

/** The engine's own reason, when it failed to start. Already localised. */
function frameFailure(): string {
  const detail = frameEl.value?.contentDocument?.getElementById('bootFailureDetail')?.textContent?.trim()
  return detail || 'The editor engine could not start.'
}

/**
 * Waits until the engine can accept a document.
 *
 * The signal is `engine-ready` on the frame's `<html>`, deliberately NOT
 * `session.ping().ready`: the session reports ready only after a document has
 * been opened and painted (`noteReady()` in `editor_file_open.mjs`), so waiting
 * for it before pushing the bytes in is a deadlock — a healthy engine times out
 * on every open. Two different questions, two different signals.
 */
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

/** Waits for the document that was pushed in to be parsed and painted. */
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

/**
 * The bytes as the EDITOR's own `Uint8Array`.
 *
 * The host page and the frame are separate realms, and the engine's parse path
 * treats its input as one of its own typed arrays (`isPdfBytes`, wasm-bindgen's
 * array copy). Building the view in the frame's realm removes the question; the
 * copy is one document, not the engine.
 */
function intoFrame(bytes: Uint8Array): Uint8Array {
  const copy = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer
  const ctor = (frameEl.value?.contentWindow as unknown as { Uint8Array?: Uint8ArrayConstructor } | null)?.Uint8Array
  return ctor ? new ctor(copy) : new Uint8Array(copy)
}

async function open() {
  loading.value = true
  error.value = ''
  dirty.value = false
  ready.value = false
  conflict.value = false
  bootProgress.value = ''
  revision = ''

  try {
    // The engine build and the document bytes are independent requests.
    const [documentInfo, src] = await Promise.all([
      call('suite.drive.api.unified.document_info', { file: props.id }),
      resolveEngineSrc(),
    ])
    info.value = documentInfo
    revision = info.value?.content_hash || ''

    const bytes = new Uint8Array(await readDocument())
    // Mount (or reuse) the frame; Vue owns its lifetime from here.
    editorSrc.value = src
    session = await waitForEngine()

    const opened = await session.execute('host.io.open', [
      intoFrame(bytes),
      info.value?.file_name || 'document.docx',
    ])
    if (!opened.ok) {
      throw new Error(opened.refusal?.message || 'The document could not be opened in the editor.')
    }
    // `host.io.open` hands the bytes over and returns; the parse is the frame's
    // own async work, so "opened" is only true once the session says so.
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

/**
 * The iframe lifecycle: inject the provider as soon as the engine loads. The
 * engine only reads `globalThis.OPENDOC_COLLABORATION` when the visitor presses
 * Share, so this is the last safe moment to attach it.
 */
function onFrameLoad() {
  injectCollaboration()
}

/** Set while a reload is intentional, so the unload guard does not fight it. */
let reloading = false

function reload() {
  // A full reload is the honest "reload latest" path: the freshest bytes are
  // fetched with no-store, the iframe reboots cleanly, and the stale editor
  // state is never reused. It is also an explicit discard: the visitor has just
  // been told their edits cannot be written over someone else's, so the guard
  // below must not ask them to confirm the thing they asked for.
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
  for (const unsubscribe of unsubscribers) unsubscribe()
  unsubscribers = []
  session = null
})
</script>
