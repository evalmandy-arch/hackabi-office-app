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
//                   { suite: 'suiteOffice', type: 'bytes', bytes, name, format }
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

  function post(message, transfer) {
    try {
      frame.postMessage({ suite: CHANNEL, ...message }, ORIGIN, transfer || [])
    } catch (cause) {
      console.error('[suite] could not talk to the host page', cause)
    }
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
    postReady()
    session.on('change', (event) => {
      post({ type: 'dirty', dirty: !!event?.detail?.dirty })
    })
    session.on('error', (event) => {
      post({ type: 'error', message: event?.detail?.message || 'The editor reported an error.' })
    })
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
  window.addEventListener('message', async (event) => {
    if (event.source !== frame || event.origin !== ORIGIN) return
    const data = event.data || {}
    if (data.suite !== CHANNEL) return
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
      default:
        return
    }
  })

  waitForSession()
})()
