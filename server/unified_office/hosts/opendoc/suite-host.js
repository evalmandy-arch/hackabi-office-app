// Suite's host bridge for the OpenDoc editor page.
//
// OpenDoc already has an in-process host session (`window.opendoc`) with the
// commands a host needs: `host.io.open` loads bytes, `host.io.export` produces
// the bytes of the open document, and `change` carries the dirty flag. This
// file is injected at build time (see scripts/build-opendoc.sh) and puts THAT
// SAME SESSION behind the suiteOffice postMessage contract used by Present and
// Sheets. It adds no second I/O path: every call goes through the engine's own
// command gate and capability checks.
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
//                   { suite: 'suiteOffice', type: 'bytes', bytes, name, format, purpose? }
//                   { suite: 'suiteOffice', type: 'notice', message }
//                   { suite: 'suiteOffice', type: 'error', message }
//
// Standing alone (a bookmark or a share link) the bridge stays out of the way,
// exactly as OpenPresent's does: the editor's own file handling is correct
// when there is no host page.
;(() => {
  const frame = window.parent
  if (frame === window) return

  const CHANNEL = 'suiteOffice'
  const ORIGIN = location.origin
  // The engine reports its source format by OOXML identifier; the host's saver
  // whitelist speaks file extensions. Normalise here so one byte-carrying
  // message is accepted by exactly the same contract as Present's.
  const FORMATS = Object.freeze({
    'org.openxmlformats.wordprocessingml.document': 'docx',
  })
  let session = null
  let fileName = ''
  let readyPosted = false
  // `window.opendoc` is installed before the wasm engine exists. Sending bytes
  // before `html.engine-ready` makes wasm-bindgen call `open()` on an
  // uninitialised module and throws __wbindgen_add_to_stack_pointer. Until the
  // engine is instantiated, answer nothing and queue the host's commands.
  let engineReady = false
  let failurePosted = false
  const queued = []

  function post(message, transfer) {
    try {
      frame.postMessage({ suite: CHANNEL, ...message }, ORIGIN, transfer || [])
    } catch (cause) {
      console.error('[suite] could not talk to the host page', cause)
    }
  }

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

  function postReady() {
    if (readyPosted) return
    readyPosted = true
    post({ type: 'ready' })
  }

  /** A detached copy: transferring an ArrayBuffer must not empty the engine's. */
  function owned(bytes) {
    if (bytes instanceof ArrayBuffer) return bytes.slice(0)
    const view = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes)
    return view.slice().buffer
  }

  function message(cause, fallback) {
    return cause instanceof Error && cause.message ? cause.message : fallback
  }

  function refusal(result, fallback) {
    return result?.refusal?.message || result?.message || fallback
  }

  function bind() {
    if (!session) return
    session.aiProvider = aiAsk
    session.on('change', (event) => {
      post({ type: 'dirty', dirty: !!event?.detail?.dirty })
    })
    // With `?hostIo=1`, the engine's own File ▸ Save / Ctrl+S sends the bytes
    // here instead of downloading them and marks the document clean. Forward
    // them as an engine-save so Drive gets them; dropping this event lost the
    // edit while the engine honestly believed it was saved. An *export* is a
    // copy and must never overwrite the open document.
    session.on('export-bytes', (event) => {
      const detail = event?.detail || {}
      if (detail.intent !== 'save' || !detail.bytes) return
      const raw = String(detail.format || '')
      const format = FORMATS[raw] || raw || 'docx'
      const bytes = owned(detail.bytes)
      post({
        type: 'bytes',
        purpose: 'engine-save',
        bytes,
        name: String(detail.name || fileName || 'document.docx'),
        format,
      }, [bytes])
    })
    session.on('error', (event) => {
      post({ type: 'error', message: event?.detail?.message || 'The editor reported an error.' })
    })
    waitForEngine()
  }

  /** `ready` means "bytes can be opened now", not "the session object exists".
   *  engine_boot.mjs adds this class only after wasm-bindgen's init resolves;
   *  the boot card's Try again removes it on a failed download. */
  function waitForEngine() {
    if (document.documentElement.classList.contains('engine-ready')) {
      engineReady = true
      postReady()
      for (const event of queued.splice(0)) void handleMessage(event)
      return
    }
    if (document.documentElement.classList.contains('engine-failed')) {
      // Say so once, but keep watching: the engine's own Try again retries the
      // wasm download in place and can still become ready afterwards.
      if (!failurePosted) {
        failurePosted = true
        post({ type: 'error', message: 'The editing engine did not finish downloading. Try again.' })
      }
    }
    setTimeout(waitForEngine, 50)
  }

  function waitForSession() {
    if (window.opendoc) {
      session = window.opendoc
      bind()
      return
    }
    setTimeout(waitForSession, 25)
  }

  // Commands arrive from the host on THIS window (the frame). Listening on
  // `frame` (the parent) only ever saw our own replies, so open/save/access
  // from the SPA were dropped and a document never loaded. The source check
  // still requires the parent, and `post()` still answers the parent.
  window.addEventListener('message', (event) => {
    if (event.source !== frame || event.origin !== ORIGIN) return
    if (!event.data || event.data.suite !== CHANNEL) return
    if (event.data.type === 'ai-provider.answer') { aiAnswer(event.data); return }
    if (!engineReady) {
      queued.push(event)
      return
    }
    void handleMessage(event)
  })

  async function handleMessage(event) {
    const data = event.data || {}
    if (!session) {
      post({ type: 'error', message: 'The editing engine is not ready yet.' })
      return
    }

    switch (data.type) {
      case 'open': {
        try {
          fileName = String(data.name || 'document.docx')
          const bytes = new Uint8Array(owned(data.bytes))
          const result = await session.execute('host.io.open', [bytes, fileName])
          if (result?.ok === false) {
            post({ type: 'error', message: refusal(result, 'The document could not be opened.') })
            return
          }
          // The boot can leave the File backstage painted over a host-opened
          // document (the engine's own Open row closes it; host.io.open does
          // not). Land on the document the host just sent, not the New page.
          try {
            const back = document.getElementById('filePageBack')
            if (back && getComputedStyle(back).display !== 'none' && !back.hidden) back.click()
          } catch { /* the backstage is optional chrome */ }
          post({ type: 'opened', name: fileName })
        } catch (cause) {
          post({ type: 'error', message: message(cause, 'The document could not be opened.') })
        }
        return
      }
      case 'save': {
        try {
          const result = await session.execute('host.io.export')
          if (result?.ok === false || !result?.value?.bytes) {
            post({ type: 'error', message: refusal(result, 'The document could not be saved.') })
            return
          }
          const value = result.value
          const bytes = owned(value.bytes)
          const name = String(value.name || fileName || 'document.docx')
          const rawFormat = String(value.format || 'docx')
          const format = FORMATS[rawFormat] || rawFormat
          post({ type: 'bytes', bytes, name, format }, [bytes])
        } catch (cause) {
          post({ type: 'error', message: message(cause, 'The document could not be saved.') })
        }
        return
      }
      case 'access': {
        const mode = data.access === 'view' ? 'review.mode.viewing' : 'review.mode.editing'
        try {
          await session.execute(mode)
        } catch (cause) {
          post({ type: 'notice', message: message(cause, 'The access mode could not be applied.') })
        }
        return
      }
      case 'ai-write': {
        const qid = String(data.qid || '')
        const action = String(data.action || 'insert')
        const text = String(data.text || '')
        const id = action === 'replace' ? 'suite.ai.replace'
          : action === 'comment' ? 'suite.ai.comment'
          : action === 'send' ? 'suite.ai.send'
          : 'suite.ai.insert'
        try {
          const result = await session.execute(id, [text])
          post({ type: 'ai-write.answer', qid, ok: result?.ok !== false, message: result?.message || result?.refusal || '' })
        } catch (cause) {
          post({ type: 'ai-write.answer', qid, ok: false, message: cause instanceof Error ? cause.message : 'The edit was refused.' })
        }
        return
      }
      case 'context': {
        const qid = String(data.qid || '')
        try {
          if (!session.ai || typeof session.ai.read !== 'function') {
            throw new Error('This editor cannot read its document.')
          }
          const maxTokens = Math.max(256, Number(data.request?.max_tokens) || 3000)
          const result = await session.ai.read({ tool: 'read', format: 'markdown', maxTokens })
          if (result?.ok === false) throw new Error(refusal(result, 'The document could not be read.'))
          const value = result?.value || {}
          let text = String(value.markdown || value.text || '')
          // Engine paragraph anchors ({#node}) are useful for node-editing, not
          // for reading: leave the text clean for the model.
          text = text.replace(/^\{#[0-9a-f]+\} ?/gm, '')
          post({
            type: 'context.answer',
            qid,
            ok: true,
            context: { title: fileName || '', text, truncated: Boolean(value.nextCursor) },
          })
        } catch (cause) {
          post({ type: 'context.answer', qid, ok: false, message: message(cause, 'The document could not be read.') })
        }
        return
      }
      case 'command': {
        if (!data.id) return
        try {
          const result = await session.execute(data.id)
          if (result?.ok === false) {
            post({ type: 'notice', message: refusal(result, 'That command is not available.') })
          }
        } catch (cause) {
          post({ type: 'notice', message: message(cause, 'That command is not available.') })
        }
        return
      }
      case 'saved':
        // host.io.export already marks the document saved; this is only the
        // confirmation the host sends after it has written the bytes to Drive.
        return
      case 'hello':
        // Idempotent handshake: a warm engine may be ready before the host has
        // a listener, so it can ask again rather than reload the page.
        if (engineReady) post({ type: 'ready' })
        return
      default:
        return
    }
  }

  waitForSession()
})()
