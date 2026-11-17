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
const frame = window.parent

const sheet = document.getElementById('sheet')

/** The file name the parent gave us, echoed back with the bytes it names. */
let fileName = 'Workbook.xlsx'
/** The last state we told the parent, so `dirty` is reported on change only. */
let dirty = false
/** One save/export at a time; the element is not reentrant about it. */
let writing = null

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
      default:
        return
    }
  }

  run().catch((cause) => {
    post({ type: 'error', message: message(cause, 'The spreadsheet could not do that.') })
  })
})

async function boot() {
  // Suite draws the title, the app chrome and the Save button; the element's
  // own header is the one region that would duplicate them.
  sheet.chrome({ header: false })
  await sheet.ready

  // This frame is a host-that-owns-the-document, and OpenCalc says exactly what
  // that means: `file.open`/`file.new` replace the workbook, and `file.save`,
  // `file.download.*` and `file.export*` write to the device instead of Drive.
  // Either would be a second storage surface for one file — a local workbook
  // opened here and then saved would land on top of the Drive one. The engine's
  // own commands carry those ids, so they are discovered rather than listed.
  try {
    const commands = await sheet.listCommands()
    const hidden = commands.filter((id) => /^file\.(new|open|save|download|export)/.test(id))
    if (hidden.length) await sheet.commands({ hidden })
  } catch (cause) {
    console.warn('[suite] could not hide the engine’s own file commands', cause)
  }

  // `source: 'api'` is our own write (the bytes we opened, or a host-side edit).
  // Treating it as a user edit is how a host that saves on every change saves
  // its own echo forever.
  void sheet.on('cellsChanged', (event) => {
    if (event && event.source !== 'api') markDirty(true)
  })
  post({ type: 'ready' })
}

boot().catch((cause) => {
  post({ type: 'error', message: message(cause, 'The spreadsheet engine could not start.') })
})
