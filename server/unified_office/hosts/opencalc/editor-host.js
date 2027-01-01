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

// AI host channel. The engine's dock lives in this page — not in suite.html —
// so the provider the Suite page lends has to be installed HERE. Without it
// `createAiProviders` sees no host function and every AI command is dead.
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
if (framed) globalThis.suiteAiProvider = aiAsk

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

/* ── The landing surface: the engine's own File page, backed by Drive ─────────
 *
 * Sheets, Writer and Present all land on the engine's own File page, not on a
 * host-drawn list. OpenCalc's File tab opens a real backstage (`openBackstage()`
 * in `ribbon.js`), but nothing exports it: the tab button is the only way in,
 * so the host clicks it. The rail's first page ("New") is empty under the
 * `wopi` preset, which is exactly where Drive's workbooks belong. */

/** Drive's workbooks, as the parent last sent them. */
let driveFiles = []
/** Which of the host-owned File pages is showing. `engine` means the visitor
 *  picked a native row (Info, Print, Share, Options) and the engine owns the
 *  pane. */
let landingSelection = null
/** One render per frame, however many mutations arrive in between. */
let driveRenderQueued = false
/** Guard the backstage observer against our own redraws. */
let driveRendering = false
let driveObserver = null

function driveIcon(id) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  svg.setAttribute('viewBox', '0 0 20 20')
  svg.setAttribute('width', '20')
  svg.setAttribute('height', '20')
  svg.setAttribute('aria-hidden', 'true')
  svg.setAttribute('class', 'rb-ico')
  const use = document.createElementNS('http://www.w3.org/2000/svg', 'use')
  use.setAttribute('href', `#fi-${id}`)
  svg.appendChild(use)
  return svg
}

function driveRow(iconId, label, desc, onClick) {
  const button = document.createElement('button')
  button.type = 'button'
  button.className = 'rb-page-item'
  const text = document.createElement('span')
  text.className = 'rb-item-text'
  const name = document.createElement('span')
  name.className = 'rb-item-label'
  name.textContent = label
  text.appendChild(name)
  if (desc) {
    const detail = document.createElement('span')
    detail.className = 'rb-item-desc'
    detail.textContent = desc
    text.appendChild(detail)
  }
  button.append(driveIcon(iconId), text)
  button.addEventListener('click', onClick)
  return button
}

/** Present's File rail has New and Export rows that the wopi preset withdraws
 *  from OpenCalc (`file.new` and the download commands). The host puts them
 *  back with the same DOM shape and real actions, so the landing shows the
 *  same list as the other two editors. */
function showSuitePage(pane, page, item) {
  for (const p of pane.querySelectorAll('.rb-page')) p.hidden = p !== page
  for (const row of pane.ownerDocument.querySelectorAll('.rb-rail-item')) {
    const on = row === item
    row.classList.toggle('is-on', on)
    row.setAttribute('aria-current', on ? 'page' : 'false')
  }
}

function suitePage(pane, key, title) {
  let page = pane.querySelector(`.rb-page[data-suite-drive="${key}"]`)
  if (!page) {
    page = document.createElement('section')
    page.className = 'rb-page'
    page.dataset.suiteDrive = key
    page.hidden = true
    const heading = document.createElement('h1')
    heading.className = 'rb-page-title'
    heading.textContent = title
    page.appendChild(heading)
    pane.appendChild(page)
  }
  return page
}

function suiteRailItem(rail, key, label, iconId, pane, page, before) {
  let item = rail.querySelector(`.rb-rail-item[data-suite-rail="${key}"]`)
  if (!item) {
    item = document.createElement('button')
    item.type = 'button'
    item.className = 'rb-rail-item'
    item.dataset.suiteRail = key
    item.append(driveIcon(iconId), Object.assign(document.createElement('span'), { textContent: label }))
    item.addEventListener('click', () => showSuitePage(pane, page, item))
    if (before && before.parentNode === rail) rail.insertBefore(item, before)
    else rail.appendChild(item)
  }
  return item
}

function runFileCommand(id) {
  const ed = engine()
  if (!ed || typeof ed.runCommand !== 'function') return
  void ed.runCommand(id)
}

/** A list row is the only thing the parent needs to route; it owns the URL. */
function askToOpen(file) {
  try {
    window.dispatchEvent(new CustomEvent('suite-drive-open', { detail: file }))
  } catch {
    // The parent is gone; nothing to route.
  }
}

/** Ask the Suite host to open a file picked on this device. The host uploads
 *  it into Drive first, so Drive stays the one file store. */
function askToDevice() {
  try {
    window.dispatchEvent(new CustomEvent('suite-drive-device'))
  } catch {
    // The parent is gone; nothing to route.
  }
}

function askToCreate() {
  try {
    window.dispatchEvent(new CustomEvent('suite-drive-create'))
  } catch {
    // The parent is gone; nothing to route.
  }
}

function sizeText(bytes) {
  const size = Number(bytes) || 0
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${Math.round(size / 1024)} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}

/** Draw Drive's workbooks into the engine's File page. Idempotent. The
 *  repaint observer is disconnected while we write: `replaceChildren` and
 *  rail/page creation are themselves mutations, and feeding them back into
 *  `scheduleDriveRender` kept the page redrawing forever. */
function renderDrivePage() {
  if (!landing || driveRendering) return
  driveRendering = true
  driveObserver?.disconnect()
  try {
    paintDrivePage()
  } finally {
    driveRendering = false
    driveObserver?.observe(document.body, { childList: true, subtree: true })
  }
}

function paintDrivePage() {
  const backstage = document.querySelector('.rb-backstage')
  if (!backstage) return
  const rail = backstage.querySelector('.rb-rail')
  const pane = backstage.querySelector('.rb-pane')
  if (!rail || !pane) return

  let page = pane.querySelector('[data-suite-drive="open"]')
  if (!page) {
    page = pane.querySelector('.rb-page')
    if (!page) return
    page.setAttribute('data-suite-drive', 'open')
    // The wopi preset withdraws New/Open, so the first page is empty; it is the
    // page Drive's list turns into "Open".
    const title = page.querySelector('.rb-page-title')
    if (title) title.textContent = 'Open'
    page.querySelector('.rb-tiles')?.remove()
  }

  // The wopi preset withdraws New, Open and every download row. Restore the
  // Present shape on every render: a capability change or a resize rebuilds the
  // native rail, so this has to be idempotent.
  const native = [...rail.querySelectorAll('.rb-rail-item:not([data-suite-rail])')]
  const openItem = native[0]
  const openLabel = openItem && openItem.querySelector('span')
  if (openLabel && (openLabel.textContent || '').trim() !== 'Open') openLabel.textContent = 'Open'
  const saveItem = native.find((row) => /Save a Copy/i.test(row.textContent || ''))
  const saveLabel = saveItem && saveItem.querySelector('span')
  if (saveLabel) saveLabel.textContent = 'Save As'
  const printItem = native.find((row) => (row.querySelector('span')?.textContent || '').trim() === 'Print')
  for (const row of native) {
    if (row === openItem || row.dataset.suiteNativeBound) continue
    row.dataset.suiteNativeBound = '1'
    row.addEventListener('click', () => { landingSelection = 'engine' }, true)
  }
  if (openItem && !openItem.dataset.suiteOpenBound) {
    openItem.dataset.suiteOpenBound = '1'
    openItem.addEventListener('click', () => {
      landingSelection = 'open'
      showSuitePage(pane, page, openItem)
    }, true)
  }

  // New: the single Blank workbook tile, as Present's BlankPresentation.
  const newPage = suitePage(pane, 'new', 'New')
  if (!newPage.querySelector('.rb-tiles')) {
    const tiles = document.createElement('div')
    tiles.className = 'rb-tiles'
    const tile = document.createElement('button')
    tile.type = 'button'
    tile.className = 'rb-tile'
    const art = document.createElement('span')
    art.className = 'rb-tile-art'
    art.appendChild(driveIcon('document_add'))
    tile.append(art, Object.assign(document.createElement('span'), {
      className: 'rb-tile-label', textContent: 'Blank workbook',
    }))
    tile.addEventListener('click', askToCreate)
    tiles.appendChild(tile)
    newPage.appendChild(tiles)
  }
  const newItem = suiteRailItem(rail, 'new', 'New', 'document_add', pane, newPage, openItem || null)
  if (!newItem.dataset.suiteSelectBound) {
    newItem.dataset.suiteSelectBound = '1'
    newItem.addEventListener('click', () => { landingSelection = 'new' })
  }

  // Export: the download rows the wopi preset withdrew from Save a Copy.
  const exportPage = suitePage(pane, 'export', 'Export')
  if (!exportPage.querySelector('.rb-page-list')) {
    const block = document.createElement('div')
    block.className = 'rb-section'
    const list = document.createElement('div')
    list.className = 'rb-page-list'
    list.append(
      driveRow('document_pdf', 'Download as PDF', 'Save the active sheet as a PDF document', () => runFileCommand('file.export-as-pdf')),
      driveRow('table', 'Excel Workbook', 'Download an .xlsx copy', () => runFileCommand('file.download.excel-xlsx')),
      driveRow('document', 'CSV', 'Values of the active sheet only', () => runFileCommand('file.download.csv-csv')),
    )
    block.appendChild(list)
    exportPage.appendChild(block)
  }
  const exportItem = suiteRailItem(rail, 'export', 'Export', 'arrow_export', pane, exportPage, printItem || null)
  if (!exportItem.dataset.suiteSelectBound) {
    exportItem.dataset.suiteSelectBound = '1'
    exportItem.addEventListener('click', () => { landingSelection = 'export' })
  }

  // A landing has no document behind the page: going back would reveal an empty
  // workbook that Drive never stored.
  const back = backstage.querySelector('.rb-back')
  if (back instanceof HTMLElement) back.style.display = 'none'

  let section = page.querySelector('#suite-drive-open')
  if (!(section instanceof HTMLElement)) {
    section = document.createElement('div')
    section.id = 'suite-drive-open'
    section.className = 'rb-section'
    page.appendChild(section)
  }
  section.replaceChildren()

  // The Open page has one primary row above Recent: open a file from this
  // device. Creating a blank workbook stays on the rail's New page.
  const actions = document.createElement('div')
  actions.className = 'rb-page-list'
  actions.appendChild(driveRow('folder_open', 'Open from this device', 'Add a spreadsheet to Drive and open it.', askToDevice))
  section.appendChild(actions)

  const recentTitle = document.createElement('h2')
  recentTitle.className = 'rb-section-title'
  recentTitle.textContent = 'Recent'
  section.appendChild(recentTitle)

  const list = document.createElement('div')
  list.className = 'rb-page-list'
  for (const file of driveFiles) {
    list.appendChild(
      driveRow(
        'grid',
        file.file_name || file.name || 'Untitled',
        sizeText(file.file_size),
        () => askToOpen(file),
      ),
    )
  }
  section.appendChild(list)
  if (!driveFiles.length) {
    const empty = document.createElement('p')
    empty.textContent = 'No spreadsheets in Drive yet.'
    empty.style.margin = '12px 0 0'
    empty.style.color = 'var(--ink-gray-6, #666)'
    section.appendChild(empty)
  }

  // Only claim the pane on the first paint, or when the visitor picked one of
  // our rows. A native row hands the pane back to the engine.
  if (landingSelection === null) landingSelection = 'open'
  if (landingSelection === 'new') showSuitePage(pane, newPage, newItem)
  else if (landingSelection === 'export') showSuitePage(pane, exportPage, exportItem)
  else if (landingSelection === 'open') showSuitePage(pane, page, openItem || newItem)
}

/** Re-render on the next frame: a ribbon rebuild emits many mutations. */
function scheduleDriveRender() {
  if (driveRenderQueued) return
  driveRenderQueued = true
  requestAnimationFrame(() => {
    driveRenderQueued = false
    renderDrivePage()
  })
}

/** The File tab is the only way into the engine's backstage. Desktop has a
 *  `.rb-file` tab; the phone bar has a `.rb-mchip` labelled File. */
function openEngineFilePage() {
  const tab = document.querySelector('.rb-file')
  if (tab instanceof HTMLElement) {
    tab.click()
    return true
  }
  const chip = [...document.querySelectorAll('.rb-mchip')]
    .find((button) => (button.textContent || '').trim() === 'File')
  if (chip instanceof HTMLElement) {
    chip.click()
    return true
  }
  return false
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
      driveFiles = Array.isArray(data.files) ? data.files : []
      window.__suiteDriveFiles = driveFiles
      window.dispatchEvent(new CustomEvent('suite-drive-files', { detail: driveFiles }))
      scheduleDriveRender()
    } catch {
      // ignore
    }
  },
  async showFilePage() {
    openEngineFilePage()
    renderDrivePage()
  },
  async 'ai-write'(data) {
    const write = globalThis.__suiteAiWrite
    const fn = data.action === 'replace' ? write?.replace : write?.insert
    const result = fn ? await fn(String(data.text || '')) : { ok: false, message: 'This editor cannot edit yet.' }
    post({ type: 'ai-write.answer', qid: String(data.qid || ''), ok: Boolean(result?.ok), message: result?.message || '' })
  },
  async context(data) {
    const qid = String(data.qid || '')
    try {
      const mod = await import(new URL('./ai/ai_adapter.mjs', document.baseURI).href)
      const ctx = await mod.adapter.context()
      post({ type: 'context.answer', qid, ok: true, context: { title: ctx?.title || '', text: ctx?.body || '' } })
    } catch (cause) {
      post({ type: 'context.answer', qid, ok: false, message: message(cause, 'The spreadsheet could not be read.') })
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
    if (data.type === 'ai-provider.answer') { aiAnswer(data); return }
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

  if (landing) {
    // The landing surface is the engine's own File page, exactly as Writer and
    // Present land. The parent sends Drive's list after `ready`; this opens the
    // page now and reopens it if a ribbon rebuild closed it.
    const ensureFilePage = () => {
      const backstage = document.querySelector('.rb-backstage')
      if (!backstage || backstage.hidden) openEngineFilePage()
      renderDrivePage()
    }
    ensureFilePage()
    let tries = 0
    const timer = window.setInterval(() => {
      tries += 1
      ensureFilePage()
      if (tries >= 20) window.clearInterval(timer)
    }, 500)
    // A capabilities change or a resize can rebuild the ribbon, which replaces
    // the backstage; redraw Drive's list when it does.
    driveObserver = new MutationObserver(scheduleDriveRender)
    driveObserver.observe(document.body, { childList: true, subtree: true })
  } else {
    watchDirty(ed)
  }
}


if (framed) {
  boot().catch((cause) => {
    post({ type: 'error', message: message(cause, 'The spreadsheet engine could not start.') })
  })
}
