import { beforeEach, describe, expect, it } from 'vitest'

import {
  documentKey,
  enqueueSave,
  forgetDocument,
  queuedSaves,
  readDocument,
  rememberDocument,
  removeQueuedSave,
} from './offlineDocuments'

function bytes(...values: number[]): ArrayBuffer {
  return new Uint8Array(values).buffer
}

describe('offline documents', () => {
  beforeEach(() => {
    document.cookie = 'user_id=offline-test@desk.hackabi.com; path=/'
  })

  it('keeps a durable local copy of the engine bytes', async () => {
    const payload = bytes(1, 2, 3, 4)
    await rememberDocument({
      id: 'FILE-1',
      name: 'FILE-1',
      fileName: 'report.docx',
      revision: 'rev-1',
      bytes: payload,
      engineBuild: 'build-1',
      canWrite: true,
      savedAt: Date.now(),
      app: 'writer',
    })

    const stored = await readDocument('FILE-1')
    expect(stored?.fileName).toBe('report.docx')
    expect(new Uint8Array(stored!.bytes)).toEqual(new Uint8Array(payload))
    expect(documentKey('FILE-1')).toContain('offline-test@desk.hackabi.com:FILE-1')

    await forgetDocument('FILE-1')
    expect(await readDocument('FILE-1')).toBeUndefined()
  })

  it('replays queued saves in the order they were made', async () => {
    const first = crypto.randomUUID()
    const second = crypto.randomUUID()
    await enqueueSave({ id: first, fileId: 'FILE-2', fileName: 'a.pdf', bytes: bytes(1), revision: '', createdAt: 1 })
    await enqueueSave({ id: second, fileId: 'FILE-2', fileName: 'a.pdf', bytes: bytes(2), revision: '', createdAt: 2 })

    expect((await queuedSaves()).map((item) => item.id)).toEqual([first, second])
    await removeQueuedSave(first)
    expect((await queuedSaves()).map((item) => item.id)).toEqual([second])
    await removeQueuedSave(second)
  })
})
