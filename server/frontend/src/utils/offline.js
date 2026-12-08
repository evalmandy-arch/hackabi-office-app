// Offline support: keep the last list you looked at, and hold on to anything
// you send while the phone has no signal.
//
// What this is NOT: offline editing. A Word file needs the OpenDoc engine, so
// the editor is online-only by design. What is cached here is the small,
// read-mostly data around the files — the room list, a room's files and
// discussion, the published forms — plus a queue for everything the user
// creates, including file bytes, replayed when the connection comes back.
import { call } from 'frappe-ui'

const DB_NAME = 'suite-offline'
const STORE = 'kv'
const QUEUE = 'queue'
const DB_VERSION = 1

export const UPLOAD_METHOD = 'suite.drive.api.files.upload_file'
export const PENDING_LABEL = 'Waiting for internet connection'

let dbPromise = null

function openDb() {
  if (dbPromise) return dbPromise
  dbPromise = new Promise((resolve, reject) => {
    if (typeof indexedDB === 'undefined') {
      reject(new Error('This browser has no IndexedDB.'))
      return
    }
    const request = indexedDB.open(DB_NAME, DB_VERSION)
    request.onupgradeneeded = () => {
      const db = request.result
      if (!db.objectStoreNames.contains(STORE)) db.createObjectStore(STORE)
      if (!db.objectStoreNames.contains(QUEUE)) {
        db.createObjectStore(QUEUE, { keyPath: 'id', autoIncrement: true })
      }
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
  return dbPromise
}

async function withStore(name, mode, run) {
  const db = await openDb()
  return new Promise((resolve, reject) => {
    const tx = db.transaction(name, mode)
    const store = tx.objectStore(name)
    let result
    try {
      result = run(store)
    } catch (err) {
      reject(err)
      return
    }
    tx.oncomplete = () => resolve(result?.result ?? result)
    tx.onerror = () => reject(tx.error)
    tx.onabort = () => reject(tx.error)
  })
}

function userScope(): string {
  const user = /(?:^|;\s*)user_id=([^;]+)/.exec(document.cookie)?.[1] || 'guest'
  return `${window.location.host}:${decodeURIComponent(user).replace(/^"|"$/g, '')}`
}

export function cacheKey(method, params) {
  const sorted = Object.keys(params || {})
    .sort()
    .reduce((acc, key) => {
      acc[key] = params[key]
      return acc
    }, {})
  return `${userScope()}:${method}:${JSON.stringify(sorted)}`
}

export async function cacheRead(key) {
  try {
    const value = await withStore(STORE, 'readonly', (store) => store.get(key))
    return value ?? null
  } catch {
    return null
  }
}

export async function cacheWrite(key, value) {
  try {
    await withStore(STORE, 'readwrite', (store) => store.put(value, key))
  } catch {
    // A cache that cannot be written is not an error the user needs to see.
  }
}

export function isOffline() {
  return typeof navigator !== 'undefined' && navigator.onLine === false
}

function looksOffline(err) {
  if (isOffline()) return true
  const text = `${err?.message || ''} ${err?.exc_type || ''}`.toLowerCase()
  return (
    text.includes('failed to fetch') ||
    text.includes('networkerror') ||
    text.includes('network error') ||
    text.includes('network request failed') ||
    text.includes('load failed') ||
    text.includes('timeout')
  )
}

export function isNetworkError(err) {
  return looksOffline(err)
}

/**
 * call(), but the last successful answer survives a lost connection.
 *
 * Returns `{ data, offline, cachedAt }`. When the network fails and nothing is
 * cached, the original error is thrown — the caller shows its normal error.
 */
export async function callOffline(method, params = {}, { cache = true } = {}) {
  const key = cacheKey(method, params)

  if (isOffline()) {
    const hit = await cacheRead(key)
    if (hit) return { data: hit.value, offline: true, cachedAt: hit.at }
    const err = new Error('You are offline and this has not been saved yet.')
    err.offline = true
    throw err
  }

  try {
    const data = await call(method, params)
    if (cache) await cacheWrite(key, { value: data, at: Date.now() })
    return { data, offline: false, cachedAt: null }
  } catch (err) {
    if (!looksOffline(err)) throw err
    const hit = await cacheRead(key)
    if (hit) return { data: hit.value, offline: true, cachedAt: hit.at }
    err.offline = true
    throw err
  }
}

// ---------------------------------------------------------------------------
// Uploads
// ---------------------------------------------------------------------------

/**
 * Upload one file with the same session and CSRF token the SPA uses.
 *
 * `frappe-ui`'s uploader wants to be in a component; this is the same request
 * without the progress UI, so it can run from the outbox.
 */
export async function uploadBlob(blob, name, parent, mime, modified) {
  const form = new FormData()
  form.append('file', blob, name)
  if (parent) form.append('parent', parent)
  form.append('total_file_size', String(blob.size))
  if (mime) form.append('file_mime_type', mime)
  if (modified) form.append('file_modified', String(modified))
  form.append('is_private', '1')

  const token =
    (typeof window !== 'undefined' &&
      (window.csrf_token || window.frappe?.csrf_token)) ||
    ''

  const response = await fetch(`/api/method/${UPLOAD_METHOD}`, {
    method: 'POST',
    credentials: 'include',
    headers: token ? { 'X-Frappe-CSRF-Token': token } : {},
    body: form,
  })

  if (!response.ok) {
    let message = 'Upload failed.'
    try {
      const body = await response.json()
      message =
        body?._server_messages ||
        body?.exception ||
        body?.message ||
        message
      if (typeof message === 'string' && message.startsWith('[')) {
        try {
          const rows = JSON.parse(message)
          const first = rows[0]
          message = typeof first === 'string' ? JSON.parse(first).message : message
        } catch {
          // keep the raw text
        }
      }
    } catch {
      // keep the default
    }
    const error = new Error(String(message).replace(/<[^>]+>/g, ' '))
    // A 5xx while the network is down looks like a server fault; treat it as
    // retryable only when the browser says we are offline.
    if (!isOffline()) error.permanent = true
    throw error
  }

  const body = await response.json()
  return body?.message || body
}

// ---------------------------------------------------------------------------
// Outbox
// ---------------------------------------------------------------------------

const listeners = new Set()
const flushListeners = new Set()

export function onQueueChange(listener) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** Called after a flush attempt with `{ sent, left, dropped }`. */
export function onQueueFlush(listener) {
  flushListeners.add(listener)
  return () => flushListeners.delete(listener)
}

async function notify() {
  const count = await queueCount()
  for (const listener of listeners) {
    try {
      listener(count)
    } catch {
      // A broken listener must not stop the queue.
    }
  }
}

export async function queueCount() {
  try {
    return await withStore(QUEUE, 'readonly', (store) => store.count())
  } catch {
    return 0
  }
}

/** Everything waiting, oldest first. */
export async function queuedActions() {
  try {
    const rows = await withStore(QUEUE, 'readonly', (store) => store.getAll())
    return (rows || []).sort((a, b) => (a.at || 0) - (b.at || 0))
  } catch {
    return []
  }
}

async function addJob(job) {
  await withStore(QUEUE, 'readwrite', (store) => store.add(job))
  await notify()
}

/** Keep a request until it can be sent. `label` is what the user typed. */
export async function queueAction(method, params, label = '') {
  await addJob({ kind: 'call', method, params, label, at: Date.now() })
}

/** Keep a file until the connection is back. The bytes live in IndexedDB. */
export async function queueUpload(file, { parent = '', label = '' } = {}) {
  // A double tap, or a browser that fires change twice, must not upload the
  // same bytes twice. Same name and size in the same folder is the same file.
  const jobs = await queuedActions()
  const duplicate = jobs.some(
    (job) =>
      job.kind === 'upload' &&
      job.parent === parent &&
      job.name === file.name &&
      (job.size || 0) === (file.size || 0),
  )
  if (duplicate) return false

  await addJob({
    kind: 'upload',
    method: UPLOAD_METHOD,
    parent,
    name: file.name,
    mime: file.type || '',
    size: file.size || 0,
    modified: file.lastModified || 0,
    blob: file,
    label: label || file.name,
    at: Date.now(),
  })
  return true
}

/**
 * Fill uploaded URLs into the JSON body of a form submission.
 *
 * `params.data` is the JSON string the forms API expects; the Attach field
 * wants a file URL, which only exists after the upload.
 */
function applyUploads(params, uploads, results) {
  let data = {}
  try {
    data = typeof params.data === 'string' ? JSON.parse(params.data) : { ...(params.data || {}) }
  } catch {
    data = {}
  }
  uploads.forEach((item, index) => {
    const result = results[index] || {}
    const url = result.file_url || result.file_url_path || result.name || ''
    if (url) data[item.field] = url
  })
  return { ...params, data: JSON.stringify(data) }
}

/**
 * Send everything waiting, oldest first. Returns `{ sent, left, dropped }`.
 *
 * A request is only removed once the server accepted it; if the connection is
 * still down the loop stops and everything stays queued. A request the server
 * rejects is dropped — retrying forever would hide a real problem.
 */
export async function flushQueue() {
  const items = await queuedActions()
  if (!items.length) return { sent: 0, left: 0, dropped: 0 }

  let sent = 0
  let dropped = 0
  for (const item of items) {
    try {
      if (item.kind === 'upload') {
        await uploadBlob(item.blob, item.name, item.parent, item.mime, item.modified)
      } else if (item.kind === 'form') {
        const results = []
        for (const upload of item.uploads || []) {
          results.push(
            await uploadBlob(
              upload.blob,
              upload.name,
              upload.parent || '',
              upload.mime,
              upload.modified,
            ),
          )
        }
        const params = applyUploads(item.params, item.uploads || [], results)
        await call(item.method, params)
      } else {
        await call(item.method, item.params)
      }
      await withStore(QUEUE, 'readwrite', (store) => store.delete(item.id))
      sent += 1
    } catch (err) {
      if (looksOffline(err) && !err?.permanent) break
      await withStore(QUEUE, 'readwrite', (store) => store.delete(item.id))
      dropped += 1
    }
  }
  await notify()
  const result = { sent, left: await queueCount(), dropped }
  for (const listener of flushListeners) {
    try {
      listener(result)
    } catch {
      // A broken listener must not stop the queue.
    }
  }
  return result
}

/**
 * Send now, or hold the request until the connection is back.
 *
 * `uploads` is `[{ field, blob, name, mime, modified }]` for a form with an
 * attachment: the files are uploaded first, then their URLs are put into the
 * JSON body. If anything fails because the network is down, the whole job is
 * queued together so it can be replayed in one piece.
 */
export async function sendOrQueue(method, params, { label = '', uploads = [] } = {}) {
  try {
    let finalParams = params
    if (uploads.length) {
      const results = []
      for (const item of uploads) {
        results.push(
          await uploadBlob(
            item.blob,
            item.name,
            item.parent || '',
            item.mime,
            item.modified,
          ),
        )
      }
      finalParams = applyUploads(params, uploads, results)
    }
    const data = await call(method, finalParams)
    return { data, queued: false }
  } catch (err) {
    if (!looksOffline(err)) throw err
    if (uploads.length) {
      await addJob({
        kind: 'form',
        method,
        params,
        uploads,
        label,
        at: Date.now(),
      })
    } else {
      await queueAction(method, params, label)
    }
    return { data: null, queued: true }
  }
}

/**
 * Flush now and whenever the browser says the connection is back.
 *
 * Only one listener is installed however many apps call this: the module is
 * loaded once per page, and the flag survives an app switch in the SPA.
 */
export function startQueueFlush() {
  if (typeof window === 'undefined') return
  if (window.__suiteQueueFlush) return
  window.__suiteQueueFlush = true
  window.addEventListener('online', () => {
    flushQueue()
  })
  if (!isOffline()) flushQueue()
}
