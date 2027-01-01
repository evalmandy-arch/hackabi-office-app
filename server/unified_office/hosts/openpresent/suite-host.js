// Suite's host bridge for the OpenPresent editor page.
//
// OpenPresent has no embeddable element. What it does have is the seam its own
// desktop shell uses (`webapp/README.md` §"In the desktop app"), installed as
// two globals:
//
//   window.__openpresentNative.open()            the platform's Open panel
//   window.__openpresentNative.save(bytes, ext, name)  where Save and every
//                                                Export hand their bytes
//   globalThis.openpresentEditor { openDeck, newDeck, runCommand }
//
// That is exactly the contract a host page needs, so this file is injected at
// build time (see `scripts/build-openpresent.sh`) and implements it over
// `postMessage` instead of the filesystem. Nothing in the upstream tree is
// edited: the hooks were built to be filled by a host, and this is a host.
//
// What is stored, and what is not:
//
//   * `File > Save` / Ctrl+S, while the name on screen is the name this page
//     opened, uploads to Drive. That is the one file this frame may write.
//   * `Save As`, `Download a Copy` and every export (PDF, PNG) download to the
//     device. A host that uploaded them would overwrite the deck with a PDF the
//     first time somebody exported one.
//   * `File > New` cannot create a Drive file from in here, so it is left to
//     the editor and its result is treated as a different document: saving it
//     downloads, never uploads. Creating a presentation belongs to Suite, where
//     a new file gets a name in Drive.
//
// Message contract (both directions, same origin only):
//
//   parent → frame  { suite: 'suiteOffice', type: 'open', bytes, name }
//                   { suite: 'suiteOffice', type: 'save' }
//                   { suite: 'suiteOffice', type: 'access', access }
//                   { suite: 'suiteOffice', type: 'saved', ok }
//                   { suite: 'suiteOffice', type: 'command', id }
//   frame → parent  { suite: 'suiteOffice', type: 'ready' }
//                   { suite: 'suiteOffice', type: 'opened', name }
//                   { suite: 'suiteOffice', type: 'dirty', dirty }
//                   { suite: 'suiteOffice', type: 'bytes', bytes, name, format, purpose }
//                   { suite: 'suiteOffice', type: 'notice', message }
//                   { suite: 'suiteOffice', type: 'error', message }

;(() => {
  const frame = window.parent
  // Opened as its own page (a share link, a bookmark): the editor's own
  // download behaviour is correct there, so the bridge stays out of the way.
  if (frame === window) return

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

  const PACKAGE_TYPES = new Set(['pptx', 'pptm'])

  /** The name this frame opened, and the only name it may upload. */
  let fileName = 'Presentation.pptx'
  /** What the parent last told us; `view` refuses a write from in here too. */
  let canWrite = true
  let dirty = false
  let lastSavedEdits = Number.NaN
  /** The edit counter as it stood when the bytes left; Drive confirms later. */
  let pendingSavedEdits = Number.NaN
  /** In-engine Save stays pending until the host says the write landed. */
  let pendingSave = null
  let engine = null
  /** The engine is usable, so `ready` can be answered at any time. */
  let engineReady = false

  const byId = (id) => document.getElementById(id)
  const onScreen = () => (byId('doc-name')?.textContent || '').trim()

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

  function owned(bytes) {
    const view = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes)
    if (view.byteOffset === 0 && view.byteLength === view.buffer.byteLength) return view.buffer
    return view.slice().buffer
  }

  function message(cause, fallback) {
    return cause instanceof Error && cause.message ? cause.message : fallback
  }

  /** The editor's own anchor download, for everything that is not the open file. */
  function downloadLocally(data, name, ext) {
    const view = data instanceof Uint8Array ? data : new Uint8Array(data)
    const blob = new Blob([view], { type: mimeFor(ext) })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = name || `presentation.${ext || 'pptx'}`
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 0)
  }

  function mimeFor(ext) {
    switch (String(ext || '').toLowerCase()) {
      case 'pdf':
        return 'application/pdf'
      case 'png':
        return 'image/png'
      case 'pptx':
        return 'application/vnd.openxmlformats-officedocument.presentationml.presentation'
      case 'pptm':
        return 'application/vnd.ms-powerpoint.presentation.macroEnabled.12'
      default:
        return 'application/octet-stream'
    }
  }

  /** Adopt the engine's edit counter as "saved", once the engine has one. */
  function adoptBaseline() {
    const now = engine ? engine.editsNow() : Number.NaN
    lastSavedEdits = Number.isFinite(now) ? now : Number.NaN
  }

  window.__openpresentNative = {
    // Suite is the only Open panel there is: a file picked from this device
    // would be a document Drive has never seen, saved over the one it has.
    open() {
      post({
        type: 'notice',
        message: 'Open presentations from Suite — your Drive is the only place a file is stored.',
      })
      return Promise.resolve(null)
    },

    save(data, ext, name) {
      const kind = String(ext || 'pptx').toLowerCase()
      const label = name || fileName

      if (!PACKAGE_TYPES.has(kind) || onScreen() !== fileName) {
        // A copy, an export, or a deck that is no longer the file we opened.
        downloadLocally(data, label, kind)
        return Promise.resolve(label)
      }
      if (!canWrite) {
        post({ type: 'error', message: 'You have view-only access to this presentation.' })
        return Promise.resolve(label)
      }

      const buffer = owned(data)
      pendingSavedEdits = engine && typeof engine.editsNow === 'function'
        ? engine.editsNow()
        : Number.NaN
      post({ type: 'bytes', bytes: buffer, name: label, format: kind, purpose: 'engine-save' }, [buffer])
      // Dirty is settled by the host's `saved` answer: the bytes leaving this
      // page is not the same thing as Drive having them, and a frame that says
      // "saved" before the write lands is lying about the one thing that
      // matters. Without `purpose` the host treated these bytes as a reply to
      // a save it never asked for and silently discarded them.
      return new Promise((resolve) => {
        const timer = setTimeout(() => {
          if (pendingSave?.resolve === resolve) pendingSave = null
          resolve(label)
        }, 180000)
        pendingSave = { resolve, timer, label }
      })
    },
  }

  window.addEventListener('message', (event) => {
    if (event.source !== frame) return
    if (event.origin !== ORIGIN) return
    const data = event.data
    if (!data || data.suite !== CHANNEL) return
  if (data.type === 'ai-provider.answer') { aiAnswer(data); return }

    const run = async () => {
      switch (data.type) {
        case 'open': {
          if (!engine) throw new Error('The presentation engine is still starting.')
          if (typeof data.name === 'string' && data.name) fileName = data.name
          await engine.openDeck(fileName, data.bytes)
          adoptBaseline()
          markDirty(false)
          post({ type: 'opened', name: fileName })
          return
        }
        case 'save': {
          if (!engine) throw new Error('The presentation engine is still starting.')
          if (!canWrite) throw new Error('You have view-only access to this presentation.')
          if (onScreen() !== fileName) {
            throw new Error(
              'This deck is no longer the file Suite opened, so saving it here would write to Drive under a name nobody chose. '
              + 'Use Save As to keep a copy.',
            )
          }
          // The editor's own Save: it produces the bytes and hands them to the
          // hook above, so the one path to storage stays the editor's.
          await engine.runCommand('file.save')
          return
        }
        case 'access':
          canWrite = data.access !== 'view'
          return
        case 'saved':
          // The host wrote the bytes to Drive. Only now is the deck clean, and
          // only the counter those bytes were taken from can say so — an edit
          // that landed while the upload was in flight is still unsaved.
          if (data.ok) {
            if (Number.isFinite(pendingSavedEdits)) lastSavedEdits = pendingSavedEdits
            else adoptBaseline()
          }
          pendingSavedEdits = Number.NaN
          if (pendingSave) {
            const { resolve, timer, label } = pendingSave
            pendingSave = null
            clearTimeout(timer)
            resolve(label)
          }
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
            post({ type: 'context.answer', qid, ok: false, message: message(cause, 'The presentation could not be read.') })
          }
          return
        }
        case 'command':
          if (engine && typeof data.id === 'string') await engine.runCommand(data.id)
          return
        case 'hello':
          // Idempotent handshake: a warm engine can post `ready` before the
          // parent page has a listener, so the parent asks when it is ready.
          if (engineReady) post({ type: 'ready' })
          return
        default:
          return
      }
    }

    run().catch((cause) => {
      post({ type: 'error', message: message(cause, 'The presentation could not do that.') })
    })
  })

  // The module graph sets `globalThis.openpresentEditor` once the engine client
  // exists; the deck itself is opened by the parent, so "ready" here means the
  // hooks are usable, not that a deck is on screen.
  async function waitForEngine(timeoutMs = 180000) {
    const started = Date.now()
    for (;;) {
      const api = globalThis.openpresentEditor
      if (api && typeof api.openDeck === 'function') return api
      if (Date.now() - started > timeoutMs) {
        throw new Error('The presentation engine did not finish starting.')
      }
      await new Promise((resolve) => setTimeout(resolve, 100))
    }
  }

  waitForEngine()
    .then(async (api) => {
      engine = api
      engineReady = true
      // The engine can open a deck now, so say so before anything optional. A
      // counter import that hangs must not sit between the parent and `open`.
      post({ type: 'ready' })

      // `editsNow()` lives in the same module instance the editor booted (same
      // URL, so the module registry hands back the one already loaded).
      try {
        const core = await import(new URL('./editor.core.js', document.baseURI).href)
        if (typeof core.editsNow === 'function') engine.editsNow = core.editsNow
      } catch (cause) {
        console.warn('[suite] no edit counter; unsaved changes will not be tracked', cause)
      }
      adoptBaseline()
      // Dirty is "the engine's edit counter moved since the last save". Polled
      // rather than pushed because the counter is only reported on the engine's
      // answers, and there is no event for it upstream.
      setInterval(() => {
        if (!engine || typeof engine.editsNow !== 'function') return
        const now = engine.editsNow()
        if (!Number.isFinite(now)) return
        if (!Number.isFinite(lastSavedEdits)) {
          lastSavedEdits = now
          return
        }
        markDirty(now !== lastSavedEdits)
      }, 1000)
    })
    .catch((cause) => {
      post({ type: 'error', message: message(cause, 'The presentation engine could not start.') })
    })
})()
