/**
 * Durable local copies and a replay queue for the WASM editors and PDF.
 *
 * The bytes are produced by the engine and stored verbatim; this module is not
 * a serializer and never interprets a document. It only decides when a local
 * copy is written, read, and replayed.
 */
import { createStore, del, get, keys, set } from 'idb-keyval'

const docs = createStore('suite-offline-documents', 'documents')
const saves = createStore('suite-offline-saves', 'queue')

export interface OfflineDocument {
  id: string
  name: string
  fileName: string
  revision: string
  bytes: ArrayBuffer
  engineBuild: string
  canWrite: boolean
  savedAt: number
  app: 'writer' | 'present' | 'sheets' | 'pdf'
}

export interface QueuedSave {
  id: string
  fileId: string
  fileName: string
  bytes: ArrayBuffer
  revision: string
  createdAt: number
}

function scope(): string {
  const user = /(?:^|;\s*)user_id=([^;]+)/.exec(document.cookie)?.[1] || 'guest'
  return `${window.location.host}:${decodeURIComponent(user).replace(/^"|"$/g, '')}`
}

export function documentKey(fileId: string): string {
  return `${scope()}:${fileId}`
}

export async function rememberDocument(doc: OfflineDocument): Promise<void> {
  await set(documentKey(doc.id), doc, docs)
  await trimDocuments()
}

export async function readDocument(fileId: string): Promise<OfflineDocument | undefined> {
  return get<OfflineDocument>(documentKey(fileId), docs)
}

export async function forgetDocument(fileId: string): Promise<void> {
  await del(documentKey(fileId), docs)
}

export async function listDocumentKeys(): Promise<string[]> {
  return (await keys(docs)).filter((key): key is string => typeof key === 'string')
}

const MAX_DOCUMENTS = 5

async function trimDocuments(): Promise<void> {
  const all = await listDocumentKeys()
  if (all.length <= MAX_DOCUMENTS) return
  const entries = await Promise.all(
    all.map(async (key) => ({ key, doc: await get<OfflineDocument>(key, docs) })),
  )
  entries
    .filter((entry) => !!entry.doc)
    .sort((a, b) => (a.doc!.savedAt || 0) - (b.doc!.savedAt || 0))
    .slice(0, all.length - MAX_DOCUMENTS)
    .forEach((entry) => void del(entry.key, docs))
}

function saveKey(id: string): string {
  return `${scope()}:${id}`
}

export async function enqueueSave(save: QueuedSave): Promise<void> {
  await set(saveKey(save.id), save, saves)
}

export async function queuedSaves(): Promise<QueuedSave[]> {
  const all = await keys(saves)
  const entries = await Promise.all(all.map((id) => get<QueuedSave>(id, saves)))
  return (entries as QueuedSave[])
    .filter((entry) => !!entry && entry.id)
    .sort((a, b) => a.createdAt - b.createdAt)
}

export async function removeQueuedSave(id: string): Promise<void> {
  await del(saveKey(id), saves)
}

export async function persistStorage(): Promise<void> {
  try {
    await navigator.storage?.persist?.()
  } catch {
    // Storage persistence is best-effort; IndexedDB still works without it.
  }
}
