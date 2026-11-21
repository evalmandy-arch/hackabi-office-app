// Suite's host bridge for OpenCalc's own editor page.
//
// `suite.html` frames the `<opencalc-sheet>` element and lets the Suite page
// draw every piece of chrome. This file is the other arrangement: the engine's
// own `editor.html` is the frame, so the header, ribbon, status bar, presence
// rail, the engine's own Quick Access Toolbar (Save/Undo/Redo) and the AI
// dock are the engine's — the same page OpenPresent already gives Slides.
// The Suite page still owns Drive, permissions and the optimistic write: its
// Save goes through this page exactly the way the engine's own Save does.
//
// Why a second host page at all, when the element exists: the AI dock
// (`patches/<engine>/ai/`) is engine-side. It reads `editor.core.js`'s live
// `state` and `wasm`, mounts a rail into `document.body`, and inserts through
// `session_paste_tsv`. None of that is reachable from a `postMessage` bridge,
// and re-implementing it against the element would be a second assistant. So
// the sheets route frames the page the assistant was written for — exactly what
// `hosts/openpresent/suite-host.js` does for decks.
//
// Message contract (both directions, same origin only). It is byte-for-byte the
// contract `suite-host.js` implements, so `useOfficeEngine` drives either page
// without knowing which one answered:
//
//   parent → frame  { suite: 'suiteOffice', type: 'open', bytes, name }
//                   { suite: 'suiteOffice', type: 'save' }
//                   { suite: 'suiteOffice', type: 'access', access }
//                   { suite: 'suiteOffice', type: 'saved', ok }
//                   { suite: 'suiteOffice', type: 'command', id }
//                   { suite: 'suiteOffice', type: 'hello' }
//   frame → parent  { suite: 'suiteOffice', type: 'ready' }
//                   { suite: 'suiteOffice', type: 'opened', name }
//                   { suite: 'suiteOffice', type: 'dirty', dirty }
//                   { suite: 'suiteOffice', type: 'bytes', bytes, name, format, purpose? }
//                   { suite: 'suiteOffice', type: 'error', message }
//
// What this page may do, and how that is enforced:
//
//   * It is loaded as `?mode=wopi`, the engine's own preset for "the host owns
//     the document, the editor is the frame and draws its chrome". That gives
//     `chrome: "web"` (the branded header), and withdraws `File > New`,
//     `File > Open`, every Download entry and the ability to take a copy — the
//     engine's rule, not a list of ids this file hopes stays complete.
//   * The host save hook (`window.__opencalcHostSave`, installed below) is what
//     the patched engine's `doSaveNative` defers to — the engine's own Save
//     (QAT, Ctrl+S, File > Save) hands the bytes straight here, and this page
//     answers with the same `suiteOffice` message the Suite Save used to.
//   * `ownsFile` also disables the engine's draft autosave, so a frame cannot
//     recover a copy the host never stored.
//
// Inert when the page is not framed: `embed.js` reads `editor.html` for its
// markup, and the marketing/demo page can still be opened directly. In either
// case `window.parent === window`, so this file does nothing.

const CHANNEL = 'suiteOffice'
const ORIGIN = location.origin
const frame = window.parent
const framed = frame !== window

/** One host save at a time — they always ride the engine's `doSaveNative`. */
let hostSaveResolve = null
const hostSaveListeners = []

/** What the engine calls when it saves: the host owns the document, the bytes mean Drive,
 *  never a download. Installed before the engine's module evaluates, so a warm engine
 *  always finds it. */
function installHostSave() {
  const ed = window.__opencalcHostSave
  if (ed) return
  window.__opencalcHostSave = async ({ bytes, name, format }) => {
    const ed2 = engine()
    if (!ed2 || !engineReady) {
      throw new Error('The spreadsheet engine is still starting.')
    }
    const buffer = owned(bytes)
    post({ type: 'bytes', bytes: buffer, name: name || fileName, format: format || 'xlsx', purpose: 'engine-save' }, [buffer])
    return new Promise((resolve) => {
      hostSaveListeners.push(resolve)
    })
  }
}

/** Tell the engine who is saving, once it is up — before boot so its first
 *  `isDirty()` poll never reports a stale document. */
function resolveHostSave(ok) {
  const listeners = hostSaveListeners.splice(0)
  for (const resolve of listeners) resolve(!!ok)
}

/** The engine namespace, assigned by `editor.core.js` once its boot finished. */
const engine = () => window.opencalcEditor || null

/** The file name the parent gave us, echoed back with the bytes it names. */
let fileName = 'Workbook.xlsx'
/** The last state we told the parent, so `dirty` is reported on change only. */
let dirty = false
/** One save at a time: `session_save` is not reentrant. */
let writing = null
/** The engine finished booting, so `ready` can be answered at any time. */
let engineReady = false
/** `isDirty()` polled from `draw()`'s cadence, not a new mutation hook. */
let dirtyTimer = 0

function post(message, transfer) {
  if (!framed) return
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
  const ed = engine()
  if (!ed) throw new Error('The spreadsheet engine is not ready yet.')
  // The parent transferred the buffer, so this is the only copy: a view over
  // it, not a second workbook.
  const ok = await ed.openBytesAsync(new Uint8Array(bytes), fileName)
  if (ok === false) {
    // A cancelled or unreadable open leaves the previous document on screen.
    // Saying `opened` here would tell the host a file is visible when it is not.
    throw new Error('The workbook could not be opened.')
  }
  ed.setDocumentName?.(fileName)
  // The engine's own baseline, so `isDirty()` is false for the bytes we just
  // installed rather than for whatever was open before.
  ed.markSaved?.()
  markDirty(false)
  post({ type: 'opened', name: fileName })
}

async function save() {
  const ed = engine()
  if (!ed) throw new Error('The spreadsheet engine is not ready yet.')
  const bytes = await ed.wasmApi().session_save()
  const buffer = owned(bytes)
  // The engine writes `.xlsx`; some Suite files are `.xlsm`, and this says what
  // the bytes ARE, not what the host should call them.
  post({ type: 'bytes', bytes: buffer, name: fileName, format: 'xlsx' }, [buffer])
}

/** What the parent may change while the workbook is open. */
const HANDLERS = {
  async open(data) {
    await open(data.bytes, typeof data.name === 'string' ? data.name : '')
  },
  async save() {
    if (!writing) writing = save().finally(() => { writing = null })
    await writing
  },
  async access(data) {
    const ed = engine()
    if (!ed) throw new Error('The spreadsheet engine is not ready yet.')
    ed.setReadOnly(data.access === 'view')
  },
  async saved(data) {
    // The host wrote the bytes to Drive. Only now is the workbook clean.
    if (!data.ok) {
      resolveHostSave(false)
      return
    }
    resolveHostSave(true)
    engine()?.markSaved?.()
    markDirty(false)
  },
  async command(data) {
    const ed = engine()
    if (!ed) throw new Error('The spreadsheet engine is not ready yet.')
    await ed.runCommand(String(data.id || ''))
  },
  async hello() {
    // A warm engine (its wasm already in the HTTP cache) can finish booting
    // before the parent page has a listener. Answering `hello` makes the
    // handshake idempotent: whoever asks last still gets `ready`.
    if (engineReady) post({ type: 'ready' })
  },
  async driveFiles(data) {
    try {
      window.__suiteDriveFiles = Array.isArray(data.files) ? data.files : []
      window.dispatchEvent(new CustomEvent('suite-drive-files', { detail: window.__suiteDriveFiles }))
    } catch {
      // ignore
    }
  },
  async showFilePage() {
    try {
      const ed = engine()
      if (ed && typeof ed.runCommand === 'function') {
        // Best-effort: engine command ids vary; try common ones.
        for (const id of ['file.menu', 'file.home', 'ui.file', 'app.file']) {
          try { await ed.runCommand(id); return } catch {}
        }
      }
    } catch {
      // ignore
    }
  },
}

if (framed) {
  installHostSave()
  window.addEventListener('message', (event) => {
    if (event.source !== frame) return
    if (event.origin !== ORIGIN) return
    const data = event.data
    if (!data || data.suite !== CHANNEL) return
    const handler = HANDLERS[data.type]
    if (!handler) return
    handler(data).catch((cause) => {
      post({ type: 'error', message: message(cause, 'The spreadsheet could not do that.') })
    })
  })
}

/** Poll for the namespace `editor.core.js` assigns when its boot finishes. */
function whenEngine() {
  return new Promise((resolve, reject) => {
    const started = Date.now()
    const tick = () => {
      const ed = engine()
      if (ed && typeof ed.wasmApi === 'function') { resolve(ed); return }
      if (Date.now() - started > 120000) {
        reject(new Error('The spreadsheet engine did not finish starting.'))
        return
      }
      setTimeout(tick, 50)
    }
    tick()
  })
}

/** `isDirty()` is an integer comparison; polling it is cheaper than a hook. */
function watchDirty(ed) {
  const tick = () => {
    try {
      markDirty(!!ed.isDirty())
    } catch {
      // A closed session or a torn-down engine says nothing new.
    }
  }
  tick()
  dirtyTimer = window.setInterval(tick, 400)
}

const params = new URLSearchParams(location.search)
const landing = params.get('landing') === '1' || params.get('suiteLanding') === '1'

async function boot() {
  if (!framed) return
  const ed = await whenEngine()

  // Belt and braces alongside `?mode=wopi`: if a proxy or an old build drops
  // the query, the frame still refuses to offer a file surface the host owns.
  // `canPrint` goes too: the engine's print path opens a window, and Suite
  // frames this page with `allow-scripts allow-same-origin` only. The header's
  // Save button drives this host's save through the engine's own `saveAs`.
  try {
    if (landing) {
      ed.setCapabilities({ mode: 'wopi', canPrint: false, canSaveAs: true, canShare: true, landing: true })
    } else {
      ed.setCapabilities({ mode: 'wopi', canPrint: false, canSaveAs: true, canShare: true })
    }
    // The Save button exists even in modes that hide the file surface; the
    // files menu's six Download entries do not — Suite owns the only file.
    const downloads = (typeof ed.listCommands === 'function' ? ed.listCommands() : [])
      .map((c) => c && c.id)
      .filter((id) => typeof id === 'string' && id.startsWith('file.download.'))
    if (downloads.length && typeof ed.setCommandRules === 'function') {
      ed.setCommandRules({ hidden: downloads })
    }
  } catch (cause) {
    console.warn('[suite] could not apply the host capability preset', cause)
  }

  engineReady = true
  // Before the host-chrome work below: those calls are about how the page
  // looks, and none may sit between an open file and its editor.
  post({ type: 'ready' })

  if (!landing) watchDirty(ed)
}


if (framed) {
  boot().catch((cause) => {
    post({ type: 'error', message: message(cause, 'The spreadsheet engine could not start.') })
  })
}
