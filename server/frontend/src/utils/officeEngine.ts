import { toast } from 'frappe-ui'
import { computed, ref, type Ref } from 'vue'

import { ai } from '@/utils/ai'
import { getMethod } from './get'
import {
  enqueueSave,
  queuedSaves,
  readDocument,
  rememberDocument,
  persistStorage,
  removeQueuedSave,
  type OfflineDocument,
} from './offlineDocuments'

/**
 * The host half of a Suite Office engine frame.
 *
 * OpenDoc, OpenCalc and OpenPresent are separate bundles served as static
 * assets under `/assets/suite/unified/<engine>/<build>/`. Each runs in an
 * iframe and speaks one small `postMessage` contract to this page (see
 * `server/unified_office/hosts/<engine>/suite-host.js`). Everything that decides where
 * bytes live stays here: this page reads the file out of Drive, pushes the
 * bytes in, and POSTs whatever comes back to the one saver for its format.
 *
 * The engine frame never sees a token, a URL or a permission — only bytes and a
 * name. That is the whole reason the contract is this small.
 */

export interface OfficeFileInfo {
  name: string
  file_name: string
  file_size: number
  content_hash: string
  modified: string
  can_write: boolean
}

export interface OfficeEngineOptions {
  /** Drive File name (the route param). */
  id: string
  /** e.g. `/assets/suite/unified/xlsx`. */
  engineRoot: string
  /** Page inside the build, e.g. `suite.html`. */
  framePage: string
  /** Query the frame needs, e.g. `?suite=1`. */
  frameQuery?: string
  /** Whitelisted API method that stores this format. */
  saveEndpoint: string
  /** What the bytes are, as the frame reports them. Only these may be written. */
  formats: readonly string[]
  /** MIME for the multipart part, and the label in the header. */
  mime: string
  label: string
  /** Human name for messages: 'spreadsheet', 'presentation'. */
  noun: string
}

interface EngineMessage {
  suite?: string
  type?: string
  bytes?: ArrayBuffer
  name?: string
  format?: string
  dirty?: boolean
  message?: string
  /** What this `bytes` message is for. `engine-save` = the engine's own
   *  Save/QAT/Ctrl+S path coming back to the host, not a response to a
   *  Suite-initiated `save` request. */
  purpose?: 'engine-save'
  /** AI provider channel (same shape the engines use with a desktop host). */
  qid?: string
  kind?: 'request' | 'cancel'
  request?: Record<string, unknown>
  response?: Record<string, unknown>
  status?: number
  error?: { message?: string }
  /** Response to a `context` request (Flow's open-document read). */
  ok?: boolean
  context?: { title?: string; text?: string; truncated?: boolean }
}

const CHANNEL = 'suiteOffice'

/**
 * Resolve an engine's current build once, for every editor host. The build id
 * is cached locally so an offline (or slow) boot opens the same build the
 * browser already has instead of waiting on current.json.
 */
export async function resolveEngineFrameSrc(
	engineRoot: string,
	framePage: string,
	query = '',
): Promise<string> {
	const key = `suite:engine-build:${engineRoot}`
	let build = ''
	try {
		const response = await fetch(`${engineRoot}/current.json`, { cache: 'no-store' })
		if (response.ok) {
			const manifest = (await response.json()) as { build?: unknown }
			if (typeof manifest.build === 'string' && /^[0-9a-z]{6,64}$/i.test(manifest.build)) {
				build = manifest.build
				try {
					localStorage.setItem(key, build)
				} catch {
					// A cached build id is a convenience, not a requirement.
				}
			}
		}
	} catch {
		// Offline: use the last build id the browser successfully resolved.
	}
	if (!build) {
		try {
			build = localStorage.getItem(key) || ''
		} catch {
			build = ''
		}
	}
	return build
		? `${engineRoot}/${build}/${framePage}${query}`
		: `${engineRoot}/${framePage}${query}`
}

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
  return `The file could not be saved (${status}).`
}

export function useOfficeEngine(options: OfficeEngineOptions, frameEl: Ref<HTMLIFrameElement | null>) {
  const info = ref<OfficeFileInfo | null>(null)
  const loading = ref(true)
  const saving = ref(false)
  const dirty = ref(false)
  const ready = ref(false)
  const error = ref('')
  const notice = ref('')
  /** Offline state: local copy written, and saves waiting to be replayed. */
  const offlineReady = ref(false)
  const offlineQueued = ref(0)
  /** The file moved on the server; nothing may be written until it is reloaded. */
  const conflict = ref(false)

  const frameSrc = ref('')
  const frameReady = ref(false)
  /** The frame has parsed and painted the bytes this page pushed in. */
  const frameOpened = ref(false)
  /** The revision token the next save is conditional on. */
  let revision = ''

  let pendingBytes: {
    resolve: (value: { bytes: ArrayBuffer; format: string; name: string }) => void
    reject: (reason: Error) => void
    timer: number
  } | null = null

  /** One abortable gateway call per dock question, keyed by the frame's qid. */
  const aiPending = new Map<string, AbortController>()
  /** Approved document edits are applied inside the frame, one undo step each. */
  const writePending = new Map<string, {
    resolve: (value: { ok: boolean; message?: string }) => void
    timer: number
  }>()
  let writeCounter = 0
  /** Flow's open-document reads: one request in flight per tool call. */
  const contextPending = new Map<string, {
    resolve: (value: { title?: string; text?: string; truncated?: boolean }) => void
    reject: (reason: Error) => void
    timer: number
  }>()
  let contextCounter = 0

  /** Set while a reload is intentional, so the unload guard does not fight it. */
  let reloading = false

  const title = computed(() => info.value?.file_name?.replace(/\.[^.]+$/, '') || '')
  const canWrite = computed(() => info.value?.can_write !== false)

  const statusText = computed(() => {
    if (error.value) return 'Not available'
    if (loading.value) return 'Loading'
    const size = Math.round((info.value?.file_size || 0) / 1024)
    const access = canWrite.value ? '' : ' · view only'
    return `${options.label} · ${size} KB${access}`
  })

  const loadingLabel = computed(() =>
    frameReady.value ? `Opening ${options.noun}…` : 'Starting the editor…',
  )

  /** A frame build is a URL; remember it so an offline boot uses the same build. */
  async function resolveFrameSrc(): Promise<string> {
    return resolveEngineFrameSrc(
      options.engineRoot,
      options.framePage,
      options.frameQuery || '',
    )
  }

  function post(message: Record<string, unknown>, transfer?: Transferable[]): void {
    const target = frameEl.value?.contentWindow
    if (!target) throw new Error('The editor is not on screen.')
    target.postMessage({ suite: CHANNEL, ...message }, window.location.origin, transfer)
  }

  /** Poll a condition, because a frame's messages are not a request/response. */
  async function until(predicate: () => boolean, timeoutMs: number, what: string): Promise<void> {
    const started = Date.now()
    for (;;) {
      if (error.value) throw new Error(error.value)
      if (predicate()) return
      if (Date.now() - started > timeoutMs) throw new Error(what)
      await new Promise((resolve) => setTimeout(resolve, 150))
    }
  }

  function onMessage(event: MessageEvent): void {
    // Only the editor frame may drive this page. Vue assigns the template ref
    // when the iframe is mounted, before it can load a document, so requiring
    // it here costs no `ready` message but closes the window where any
    // same-origin window could spoof editor state before the ref existed.
    const target = frameEl.value?.contentWindow
    if (!target || event.source !== target) return
    if (event.origin !== window.location.origin) return
    const data = (event.data || {}) as EngineMessage
    if (data.suite !== CHANNEL || typeof data.type !== 'string') return

    switch (data.type) {
      case 'ready':
        frameReady.value = true
        notice.value = ''
        return
      case 'opened':
        frameOpened.value = true
        return
      case 'dirty':
        dirty.value = Boolean(data.dirty)
        return
      case 'notice':
        notice.value = data.message || ''
        if (data.message) toast.info(data.message)
        return
      case 'error':
        if (pendingBytes) {
          // The request is settled now; its 180 s timer must not survive to
          // null out a *later* save while that one is still in flight.
          window.clearTimeout(pendingBytes.timer)
          pendingBytes.reject(new Error(data.message || 'The editor failed.'))
          pendingBytes = null
        }
        // Before the engine is up this is a boot failure; after it, the frame
        // reports a failed command and the page stays usable.
        if (!ready.value) error.value = data.message || 'The editor could not start.'
        else if (data.message) toast.error(data.message)
        return
      case 'ai-provider': {
        // The engine's AI dock asks us, never a provider directly. The host
        // resolves credentials and workflows, then answers with the same
        // OpenAI-shaped response the engine's adapters expect.
        if (data.kind === 'cancel' && data.qid) {
          const controller = aiPending.get(data.qid)
          if (controller) {
            aiPending.delete(data.qid)
            controller.abort()
          }
          return
        }
        if (data.kind !== 'request' || !data.qid || !data.request) return
        const qid = data.qid
        const controller = new AbortController()
        aiPending.set(qid, controller)
        const answer = (payload: Record<string, unknown>) => {
          // A cancellation removes the qid first; its late result is discarded
          // instead of being posted for a question the dock no longer has.
          if (aiPending.get(qid) !== controller) return
          aiPending.delete(qid)
          try {
            post({ type: 'ai-provider.answer', qid, ...payload })
          } catch {
            // The frame left while the gateway was answering.
          }
        }
        void ai
          .chat(data.request, String(data.purpose || 'chat'), controller.signal)
          .then((response) => answer({ response }))
          .catch((cause: unknown) => {
            if (controller.signal.aborted) return
            answer({
              error: { message: cause instanceof Error ? cause.message : 'The AI request failed.' },
              status: 500,
            })
          })
        return
      }
      case 'ai-provider.cancel': {
        if (!data.qid) return
        const controller = aiPending.get(data.qid)
        if (controller) {
          aiPending.delete(data.qid)
          controller.abort()
        }
        return
      }
      case 'ai-write.answer': {
        const qid = String(data.qid || '')
        const waiting = writePending.get(qid)
        if (!waiting) return
        writePending.delete(qid)
        window.clearTimeout(waiting.timer)
        waiting.resolve({
          ok: Boolean(data.ok),
          message: typeof data.message === 'string' ? data.message : '',
        })
        return
      }
      case 'context.answer': {
        const qid = String(data.qid || '')
        const waiting = contextPending.get(qid)
        if (!waiting) return
        contextPending.delete(qid)
        window.clearTimeout(waiting.timer)
        if (data.ok) {
          waiting.resolve({
            title: String(data.context?.title || ''),
            text: String(data.context?.text || ''),
            truncated: Boolean(data.context?.truncated),
          })
        } else {
          waiting.reject(
            new Error(typeof data.message === 'string' && data.message ? data.message : 'The document could not be read.'),
          )
        }
        return
      }
      case 'bytes': {
        if (data.purpose === 'engine-save') {
          // The engine saved itself (QAT Save / Ctrl+S). Same bytes → same
          // write path, but this page was not waiting for them.
          void writeEngineSave(data)
          return
        }
        const waiting = pendingBytes
        pendingBytes = null
        if (waiting) window.clearTimeout(waiting.timer)
        if (!waiting || !data.bytes) return
        waiting.resolve({
          bytes: data.bytes,
          format: String(data.format || ''),
          name: String(data.name || ''),
        })
        return
      }
      default:
        return
    }
  }

  /** Read the file out of Drive, falling back to the durable local copy. */
  async function readFile(fallback?: ArrayBuffer): Promise<ArrayBuffer> {
    if (!navigator.onLine && fallback) return fallback
    try {
      const response = await fetch(
        `/api/method/suite.drive.api.files.get_file_content?entity_name=${encodeURIComponent(options.id)}&trigger_download=0`,
        { credentials: 'include', headers: { Accept: 'application/octet-stream' }, cache: 'no-store' },
      )
      if (!response.ok) throw new Error(`Could not fetch the file (${response.status})`)
      return response.arrayBuffer()
    } catch (cause) {
      if (fallback) return fallback
      throw cause
    }
  }

  /** The one network write path. Returns the new revision token. */
  async function postBytes(
    bytes: ArrayBuffer,
    format: string,
    name: string,
    expectedRevision: string,
  ): Promise<string> {
    if (format && !options.formats.includes(format)) {
      throw new Error(
        `The editor produced ${format.toUpperCase()} bytes rather than ${options.label}, so nothing was saved.`,
      )
    }
    const form = new FormData()
    form.append('document', new Blob([bytes], { type: options.mime }), name)
    const params = new URLSearchParams({ file: options.id })
    if (expectedRevision) params.set('expected_content_hash', expectedRevision)
    const response = await fetch(`/api/method/${options.saveEndpoint}?${params}`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'X-Frappe-CSRF-Token': (window as Window & { csrf_token?: string }).csrf_token || '' },
      body: form,
    })
    const payload = (await response.json().catch(() => ({}))) as Record<string, unknown>
    if (!response.ok || payload.exc) throw new Error(saveErrorMessage(payload, response.status))
    return String(((payload.message || {}) as { content_hash?: string }).content_hash || '')
  }

  function isOfflineError(cause: unknown): boolean {
    return (
      !navigator.onLine ||
      cause instanceof TypeError ||
      /failed to fetch|networkerror|offline/i.test(String(cause))
    )
  }

  async function localDocument(bytes: ArrayBuffer, name: string): Promise<OfflineDocument> {
    return {
      id: options.id,
      name: options.id,
      fileName: name,
      revision,
      bytes,
      engineBuild: '',
      canWrite: canWrite.value,
      savedAt: Date.now(),
      app: options.label === 'DOCX' ? 'writer' : options.label === 'PPTX' ? 'present' : 'sheets',
    }
  }

  async function updateQueueCount(): Promise<void> {
    offlineQueued.value = (await queuedSaves()).filter((item) => item.fileId === options.id).length
  }

  /** POST the bytes to Drive; offline writes are kept durably and replayed later. */
  async function writeBytes(bytes: ArrayBuffer, format: string): Promise<void> {
    const name = info.value?.file_name || `${options.noun}.${options.label.toLowerCase()}`
    try {
      revision = await postBytes(bytes, format, name, revision)
      dirty.value = false
      conflict.value = false
      await rememberDocument(await localDocument(bytes, name))
      await updateQueueCount()
      await refreshInfo()
    } catch (cause) {
      if (!isOfflineError(cause)) throw cause
      await rememberDocument(await localDocument(bytes, name))
      await enqueueSave({
        id: crypto.randomUUID(),
        fileId: options.id,
        fileName: name,
        bytes,
        revision,
        createdAt: Date.now(),
      })
      await updateQueueCount()
      dirty.value = false
      notice.value = 'Saved on this device — it will sync when you are back online.'
    }
  }

  /** Replay local saves in order once the connection returns. */
  async function syncQueue(): Promise<void> {
    if (!navigator.onLine) return
    const pending = (await queuedSaves()).filter((item) => item.fileId === options.id)
    for (const item of pending) {
      try {
        revision = await postBytes(item.bytes, options.formats[0], item.fileName, item.revision)
        await removeQueuedSave(item.id)
        await rememberDocument(await localDocument(item.bytes, item.fileName))
        dirty.value = false
      } catch (cause) {
        const message = cause instanceof Error ? cause.message : String(cause)
        if (/changed on the server/i.test(message)) {
          conflict.value = true
          notice.value = 'This file changed on the server while you were offline.'
          break
        }
        if (isOfflineError(cause)) break
        notice.value = message
        break
      }
    }
    await updateQueueCount()
    if (!offlineQueued.value && !conflict.value) notice.value = ''
  }

  /** Re-read size/hash after a save so the header is not stale. Never fatal. */
  async function refreshInfo(): Promise<void> {
    try {
      info.value = await getMethod<OfficeFileInfo>('suite.drive.api.unified.document_info', {
        file: options.id,
      })
    } catch {
      // The save already succeeded; a stale header is not worth an error banner.
    }
  }

  /** The Suite-side Save button: ask the frame for the bytes, then store them. */
  async function writeEngineSave(data: EngineMessage): Promise<void> {
    if (!data.bytes) return
    try {
      // A frame that omits the format gets this editor's own format, never the
      // Sheets extension hardcoded here when Writer/Present were added.
      await writeBytes(data.bytes, String(data.format || options.formats[0]))
      try {
        post({ type: 'saved', ok: true })
      } catch {
        // The frame left; nothing to tell.
      }
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : `The ${options.noun} could not be saved.`
      if (/changed on the server/i.test(message)) {
        conflict.value = true
      }
      try {
        post({ type: 'saved', ok: false })
      } catch {
        // The frame left; nothing to tell.
      }
      toast.error(message)
    }
  }

  async function save(): Promise<void> {
    if (!ready.value || saving.value || conflict.value || !canWrite.value) return
    saving.value = true
    try {
      const bytes = await new Promise<{ bytes: ArrayBuffer; format: string; name: string }>(
        (resolve, reject) => {
          const timer = window.setTimeout(() => {
            pendingBytes = null
            reject(new Error(`The ${options.noun} engine did not return its bytes.`))
          }, 180000)
          pendingBytes = { resolve, reject, timer }
          try {
            post({ type: 'save' })
          } catch (cause) {
            window.clearTimeout(timer)
            pendingBytes = null
            reject(cause instanceof Error ? cause : new Error('The editor is not on screen.'))
          }
        },
      )
      await writeBytes(bytes.bytes, bytes.format)
      // Tell the frame the write landed: it holds "unsaved changes" until Drive
      // has the bytes, not until the bytes left it.
      try {
        post({ type: 'saved', ok: true })
      } catch {
        // The frame left; nothing to tell.
      }
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : `The ${options.noun} could not be saved.`
      if (/changed on the server/i.test(message)) {
        conflict.value = true
        return
      }
      try {
        post({ type: 'saved', ok: false })
      } catch {
        // The frame left; nothing to tell.
      }
      toast.error(message)
    } finally {
      saving.value = false
    }
  }

  async function open(): Promise<void> {
    loading.value = true
    error.value = ''
    dirty.value = false
    ready.value = false
    frameReady.value = false
    frameOpened.value = false
    conflict.value = false
    notice.value = ''
    revision = ''

    try {
      const local = await readDocument(options.id).catch(() => undefined)
      let found: OfficeFileInfo
      try {
        found = await getMethod<OfficeFileInfo>('suite.drive.api.unified.document_info', {
          file: options.id,
        })
      } catch (cause) {
        if (!local) throw cause
        found = {
          name: options.id,
          file_name: local.fileName,
          file_size: local.bytes.byteLength,
          content_hash: local.revision,
          modified: '',
          can_write: local.canWrite,
        }
        offlineReady.value = true
        notice.value = 'Working from your offline copy.'
      }
      info.value = found
      revision = found.content_hash || ''

      const [bytes, src] = await Promise.all([readFile(local?.bytes), resolveFrameSrc()])
      void rememberDocument({
        id: options.id,
        name: options.id,
        fileName: found.file_name,
        revision,
        bytes,
        engineBuild: '',
        canWrite: found.can_write,
        savedAt: Date.now(),
        app: options.label === 'DOCX' ? 'writer' : options.label === 'PPTX' ? 'present' : 'sheets',
      })
      void updateQueueCount()
      // A collaboration invite is the room key in the page URL. The engine
      // reads `?room=` / `?doc=` on its own window, and `?collab=` names the
      // collaboration endpoint; the document bytes still come from Drive with
      // Drive permissions regardless of the room.
      const qp = new URLSearchParams(window.location.search)
      const extras: string[] = []
      const room = qp.get('room')
      if (room && /^[A-Za-z0-9-]{8,64}$/.test(room)) extras.push(`room=${encodeURIComponent(room)}`)
      const doc = qp.get('doc')
      if (doc && /^[A-Za-z0-9-]{8,64}$/.test(doc)) extras.push(`doc=${encodeURIComponent(doc)}`)
      const collab = qp.get('collab')
      if (collab && /^wss?:\/\/[A-Za-z0-9._\-/:@]+$/.test(collab) && collab.length <= 200) {
        extras.push(`collab=${encodeURIComponent(collab)}`)
      }
      const join = extras.length
        ? src + (src.includes('?') ? '&' : '?') + extras.join('&')
        : src
      frameSrc.value = join

      // A warm engine can finish booting before this page has an `iframe`
      // element, and its one `ready` is then lost. Asking again is the cheap,
      // idempotent half of the handshake: the host page answers every `hello`
      // once it is up, so the two sides cannot get out of step.
      const ask = window.setInterval(() => {
        try {
          post({ type: 'hello' })
        } catch {
          // The frame is not on screen yet; the next tick tries again.
        }
      }, 500)
      try {
        await until(() => frameReady.value, 240000, 'The editor engine did not finish starting. The first load downloads several megabytes, so check the connection and try again.')
      } finally {
        window.clearInterval(ask)
      }

      post({ type: 'access', access: found.can_write ? 'edit' : 'view' })
      // The buffer is handed over, not copied: a workbook is the one thing
      // worth not duplicating on the way into the engine.
      post({ type: 'open', bytes, name: found.file_name }, [bytes])

      // `open` hands the bytes over; the parse is the frame's own async work,
      // so it says `opened` only once the document is on screen.
      await until(
        () => frameOpened.value,
        180000,
        `The ${options.noun} reached the editor but it did not finish opening.`,
      )

      ready.value = true
    } catch (cause) {
      error.value = cause instanceof Error ? cause.message : `Unable to open this ${options.noun}`
    } finally {
      loading.value = false
    }
  }

  /** Run one of the engine's own commands (a slide show, for instance). */
  function command(id: string): void {
    if (!ready.value) return
    try {
      post({ type: 'command', id })
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : 'The editor is not on screen.')
    }
  }

  function reload(): void {
    // A full reload is the honest "reload latest" path: the freshest bytes are
    // fetched with no-store, the frame reboots cleanly, and the stale editor
    // state is never reused. It is also an explicit discard — the visitor has
    // just been told their edits cannot be written over someone else's — so the
    // unload guard must not ask them to confirm the thing they asked for.
    reloading = true
    window.location.reload()
  }

  function warnBeforeUnload(event: BeforeUnloadEvent): void {
    if (!dirty.value || reloading) return
    event.preventDefault()
    event.returnValue = ''
  }

  function mount(): void {
    // Registered before the iframe is inserted (see below), because a warm
    // engine can post `ready` within milliseconds of the frame loading.
    window.addEventListener('beforeunload', warnBeforeUnload)
    window.addEventListener('online', syncQueue)
    void persistStorage()
    void syncQueue()
  }

  function unmount(): void {
    window.removeEventListener('message', onMessage)
    window.removeEventListener('beforeunload', warnBeforeUnload)
    window.removeEventListener('online', syncQueue)
    if (pendingBytes) {
      window.clearTimeout(pendingBytes.timer)
      pendingBytes = null
    }
    for (const controller of aiPending.values()) controller.abort()
    aiPending.clear()
    for (const waiting of writePending.values()) window.clearTimeout(waiting.timer)
    writePending.clear()
    for (const waiting of contextPending.values()) {
      window.clearTimeout(waiting.timer)
      waiting.reject(new Error('The editor closed before it could answer.'))
    }
    contextPending.clear()
  }

  function askWrite(action: 'insert' | 'replace' | 'comment' | 'send', text: string) {
    return new Promise<{ ok: boolean; message?: string }>((resolve) => {
      const qid = `ai-write:${++writeCounter}`
      const timer = window.setTimeout(() => {
        if (!writePending.delete(qid)) return
        resolve({ ok: false, message: 'The editor did not answer in time.' })
      }, 30000)
      writePending.set(qid, { resolve, timer })
      try {
        post({ type: 'ai-write', qid, action, text })
      } catch {
        writePending.delete(qid)
        window.clearTimeout(timer)
        resolve({ ok: false, message: 'The editor is not on screen.' })
      }
    })
  }

  const write = {
    insert: (text: string) => askWrite('insert', text),
    replace: (text: string) => askWrite('replace', text),
    comment: (text: string) => askWrite('comment', text),
    send: (text: string) => askWrite('send', text),
  }

  /** Flow's view of the open document: identity is the host page's, content
   *  comes from the engine's own live state over the same postMessage bridge. */
  function readContext(request: { max_chars?: number } = {}) {
    return new Promise<{ title?: string; text?: string; truncated?: boolean }>((resolve, reject) => {
      const qid = `context:${++contextCounter}`
      const maxChars = Math.max(1000, Math.min(Number(request.max_chars) || 12000, 50000))
      const timer = window.setTimeout(() => {
        if (!contextPending.delete(qid)) return
        reject(new Error('The editor did not answer in time.'))
      }, 10000)
      contextPending.set(qid, { resolve, reject, timer })
      try {
        post({
          type: 'context',
          qid,
          request: { max_chars: maxChars, max_tokens: Math.max(256, Math.ceil(maxChars / 4)) },
        })
      } catch {
        contextPending.delete(qid)
        window.clearTimeout(timer)
        reject(new Error('The editor is not on screen.'))
      }
    })
  }

  // Listen from setup time, not `onMounted`. A warm engine (its wasm and
  // assets already in the HTTP cache) can post `ready` before the parent's
  // mounted hook runs, and a missed `ready` left the page stuck on "Starting
  // the editor..." with no way to recover except a manual reload.
  window.addEventListener('message', onMessage)

  return {
    info,
    loading,
    saving,
    dirty,
    ready,
    error,
    conflict,
    notice,
    offlineReady,
    offlineQueued,
    syncQueue,
    frameSrc,
    frameReady,
    title,
    statusText,
    loadingLabel,
    canWrite,
    open,
    save,
    command,
    write,
    readContext,
    reload,
    mount,
    unmount,
  }
}
