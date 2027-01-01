// Suite's host page for `<opencalc-sheet>`.
//
// OpenCalc ships the editor as a custom element with a real API — `open`,
// `save`, `on`, `configure`, `chrome` — so there is nothing to patch and no
// protocol to invent on the engine side. This file is the whole bridge: the
// parent page (Suite's Spreadsheet route) owns Drive, permissions and the Save
// button, and asks for bytes over `postMessage`; this page talks to the
// element.
//
// Why a frame at all, when the element could be mounted in the Suite page:
// the element brings its own ribbon, stylesheet, Web Workers and a multi-
// megabyte WebAssembly module, all resolved relative to its own URL. Keeping
// that in its own document means the Suite bundle never has to know the
// engine's asset graph, and a failed engine costs a frame, not the app.
//
// Message contract (both directions, same origin only):
//
//   parent → frame  { suite: 'suiteOffice', type: 'open', bytes, name }
//                   { suite: 'suiteOffice', type: 'save' }
//                   { suite: 'suiteOffice', type: 'access', access }
//                   { suite: 'suiteOffice', type: 'saved', ok }
//   frame → parent  { suite: 'suiteOffice', type: 'ready' }
//                   { suite: 'suiteOffice', type: 'opened', name }
//                   { suite: 'suiteOffice', type: 'dirty', dirty }
//                   { suite: 'suiteOffice', type: 'bytes', bytes, name, format }
//                   { suite: 'suiteOffice', type: 'error', message }
//
// `bytes` crosses as a transferable ArrayBuffer in both directions, because a
// workbook is the one thing worth not copying twice.

import './embed.js'

const CHANNEL = 'suiteOffice'
const ORIGIN = location.origin
  globalThis.suiteAiProvider = aiAsk
  // AI host channel: the engine's dock asks Suite, which owns the key and the
  // workflow. No key, prompt or document text is stored in this frame.
  const aiWaiting = new Map()
  let aiCounter = 0
  function aiAsk(request, options = {}) {
    const qid = `ai-provider:${++aiCounter}`
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        if (aiWaiting.delete(qid)) reject(new Error('timeout'))
      }, 120000)
      aiWaiting.set(qid, { resolve, reject, timer })
      options.signal?.addEventListener?.('abort', () => {
        if (!aiWaiting.delete(qid)) return
        clearTimeout(timer)
        post({ type: 'ai-provider', qid, kind: 'cancel', request: null })
        const error = new Error('aborted')
        error.name = 'AbortError'
        reject(error)
      }, { once: true })
      post({ type: 'ai-provider', qid, kind: 'request', request, purpose: options.purpose || 'chat' })
    })
  }
  function aiAnswer(data) {
    const id = String(data.qid || '')
    const waiting = aiWaiting.get(id)
    if (!waiting) return
    aiWaiting.delete(id)
    clearTimeout(waiting.timer)
    if (data.error) waiting.resolve({ error: data.error, status: data.status || 0 })
    else waiting.resolve(data.response || null)
  }

const frame = window.parent

const sheet = document.getElementById('sheet')

/** The file name the parent gave us, echoed back with the bytes it names. */
let fileName = 'Workbook.xlsx'
/** The last state we told the parent, so `dirty` is reported on change only. */
let dirty = false
/** One save/export at a time; the element is not reentrant about it. */
let writing = null
/** The element finished booting, so `ready` can be answered at any time. */
let engineReady = false

function post(message, transfer) {
  try {
    frame.postMessage({ suite: CHANNEL, ...message }, ORIGIN, transfer || [])
  } catch (cause) {
    console.error('[suite] could not talk to the host page', cause)
  }
}

function markDirty(value) {
  if (dirty === value) return
  dirty = value
  post({ type: 'dirty', dirty: value })
}

/** A `Uint8Array`'s buffer, transferable, and never a view over something else. */
function owned(bytes) {
  const view = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes)
  if (view.byteOffset === 0 && view.byteLength === view.buffer.byteLength) return view.buffer
  return view.slice().buffer
}

function message(cause, fallback) {
  return cause instanceof Error && cause.message ? cause.message : fallback
}

async function open(bytes, name) {
  if (name) fileName = name
  // The element copies what it needs; the transfer is the parent's, so build a
  // view over the buffer it sent rather than a second copy of the workbook.
  await sheet.open(new Uint8Array(bytes), fileName)
  markDirty(false)
  post({ type: 'opened', name: fileName })
}

async function save() {
  const bytes = await sheet.save()
  const buffer = owned(bytes)
  // The element writes `.xlsx`; some Suite files are `.xlsm`, and the bytes are
  // the same package either way, so the host decides the name and this says
  // what they ARE.
  post({ type: 'bytes', bytes: buffer, name: fileName, format: 'xlsx' }, [buffer])
  // Not clean yet: the host has to write it to Drive first and say so.
}

window.addEventListener('message', (event) => {
  if (event.source !== frame) return
  if (event.origin !== ORIGIN) return
  const data = event.data
  if (!data || data.suite !== CHANNEL) return
  if (data.type === 'ai-provider.answer') { aiAnswer(data); return }

  const run = async () => {
    switch (data.type) {
      case 'open':
        await open(data.bytes, typeof data.name === 'string' ? data.name : '')
        return
      case 'save':
        if (!writing) writing = save().finally(() => { writing = null })
        await writing
        return
      case 'access':
        await sheet.configure({ access: data.access === 'view' ? 'view' : 'edit' })
        return
      case 'saved':
        // The host wrote the bytes to Drive. Only now is the workbook clean.
        if (data.ok) markDirty(false)
        return
      case 'ai-write': {
        const qid = String(data.qid || '')
        const write = globalThis.__suiteAiWrite
        const fn = data.action === 'replace' ? write?.replace : write?.insert
        try {
          const result = fn ? await fn(String(data.text || '')) : { ok: false, message: 'This editor cannot edit yet.' }
          post({ type: 'ai-write.answer', qid, ok: Boolean(result?.ok), message: result?.message || '' })
        } catch (cause) {
          post({ type: 'ai-write.answer', qid, ok: false, message: cause instanceof Error ? cause.message : 'The edit was refused.' })
        }
        return
      }
      case 'context': {
        const qid = String(data.qid || '')
        try {
          const mod = await import(new URL('./ai/ai_adapter.mjs', document.baseURI).href)
          const ctx = await mod.adapter.context()
          post({ type: 'context.answer', qid, ok: true, context: { title: ctx?.title || '', text: ctx?.body || '' } })
        } catch (cause) {
          post({ type: 'context.answer', qid, ok: false, message: message(cause, 'The spreadsheet could not be read.') })
        }
        return
      }
      case 'hello':
        // A warm engine (its wasm already in the HTTP cache) can finish booting
        // before the parent page has a listener. Answering `hello` makes the
        // handshake idempotent: whoever asks last still gets `ready`.
        if (engineReady) post({ type: 'ready' })
        return
      default:
        return
    }
  }

  run().catch((cause) => {
    post({ type: 'error', message: message(cause, 'The spreadsheet could not do that.') })
  })
})

/** Resolve `promise`, or reject once `ms` have passed. */
function within(promise, ms, what) {
  return Promise.race([
    promise,
    new Promise((_, reject) => setTimeout(() => reject(new Error(what)), ms)),
  ])
}

async function boot() {
  await sheet.ready
  engineReady = true

  // The engine is up, so the host may send the file. `ready` goes out before
  // any of the host-chrome work below: those calls are about how this page
  // looks (no second header) and which commands exist, and none of them may
  // sit between an open file and its editor. A call that never settles used to
  // hold the whole handshake here, and the Suite page waited on "Starting the
  // editor…" forever.
  post({ type: 'ready' })

  // Suite draws the title, the app chrome and the Save button; the element's
  // own header is the one region that would duplicate them.
  sheet.chrome({ header: false })

  // This frame is a host-that-owns-the-document, and OpenCalc says exactly what
  // that means: `file.open`/`file.new` replace the workbook, and `file.save`,
  // `file.download.*` and `file.export*` write to the device instead of Drive.
  // Either would be a second storage surface for one file — a local workbook
  // opened here and then saved would land on top of the Drive one. The engine's
  // own commands carry those ids, so they are discovered rather than listed.
  try {
    const commands = await within(sheet.listCommands(), 30000, 'the command list took too long')
    const hidden = commands.filter((id) => /^file\.(new|open|save|download|export)/.test(id))
    if (hidden.length) await within(sheet.commands({ hidden }), 30000, 'hiding the file commands took too long')
  } catch (cause) {
    console.warn('[suite] could not hide the engine’s own file commands', cause)
  }

  // `source: 'api'` is our own write (the bytes we opened, or a host-side edit).
  // Treating it as a user edit is how a host that saves on every change saves
  // its own echo forever.
  void sheet.on('cellsChanged', (event) => {
    if (event && event.source !== 'api') markDirty(true)
  })
}

boot().catch((cause) => {
  post({ type: 'error', message: message(cause, 'The spreadsheet engine could not start.') })
})
