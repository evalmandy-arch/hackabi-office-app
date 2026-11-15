import { describe, expect, it, vi } from 'vitest'

import {
  mountEditor,
  type EditorMount,
  type EditorTransport,
  type HostSession,
} from './editorHost'

const session: HostSession = {
  resourceType: 'File',
  resourceId: 'file-1',
  revision: 'hash-1',
  mode: 'edit',
  theme: 'light',
  locale: 'en',
  title: 'Quarterly report.docx',
}

const transport: EditorTransport = {
  read: vi.fn(async () => new ArrayBuffer(0)),
  write: vi.fn(async () => ({ revision: 'hash-2' })),
}

describe('mountEditor', () => {
  it('hands the bundle one options object and forwards save/dispose', async () => {
    const container = document.createElement('div')
    const emit = vi.fn()
    const save = vi.fn(async () => 'hash-2')
    const dispose = vi.fn()

    const mount: EditorMount = vi.fn(async (options) => {
      expect(options.container).toBe(container)
      expect(options.session).toBe(session)
      expect(options.transport).toBe(transport)
      expect(options.emit).toBe(emit)
      container.append(document.createElement('span'))
      return { save, dispose }
    })

    const handle = await mountEditor(container, session, transport, mount, emit)

    expect(mount).toHaveBeenCalledTimes(1)
    expect(container.childElementCount).toBe(1)

    await expect(handle.save!()).resolves.toBe('hash-2')
    expect(save).toHaveBeenCalledTimes(1)
  })

  it('disposes once and clears the container', async () => {
    const container = document.createElement('div')
    const dispose = vi.fn()
    const mount: EditorMount = async (options) => {
      options.container.append(document.createElement('span'))
      return { dispose }
    }

    const handle = await mountEditor(container, session, transport, mount)

    await handle.dispose()
    await handle.dispose()

    expect(dispose).toHaveBeenCalledTimes(1)
    expect(container.childElementCount).toBe(0)
  })

  it('clears the container when the editor throws on dispose', async () => {
    const container = document.createElement('div')
    const mount: EditorMount = async (options) => {
      options.container.append(document.createElement('span'))
      return {
        dispose: () => {
          throw new Error('teardown failed')
        },
      }
    }

    const handle = await mountEditor(container, session, transport, mount)

    await expect(handle.dispose()).rejects.toThrow('teardown failed')
    expect(container.childElementCount).toBe(0)
  })

  it('clears the container and rethrows when the bundle fails to mount', async () => {
    const container = document.createElement('div')
    container.append(document.createElement('span'))
    const mount: EditorMount = async () => {
      throw new Error('bundle exploded')
    }

    await expect(mountEditor(container, session, transport, mount)).rejects.toThrow(
      'bundle exploded',
    )
    expect(container.childElementCount).toBe(0)
  })

  it('has no save handle for read-only editors', async () => {
    const container = document.createElement('div')
    const handle = await mountEditor(container, session, transport, async () => ({
      dispose: () => {},
    }))

    expect(handle.save).toBeUndefined()
  })
})
