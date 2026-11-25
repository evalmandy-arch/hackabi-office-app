import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, ref } from 'vue'

// The page under test is a thin host: everything that talks to the engine or
// to Drive is mocked, so the assertions below are about the wiring this page
// owns -- which engine it opens, which query it boots, and what it draws into
// the engine's File page.
const mocks = vi.hoisted(() => ({
  useOfficeEngine: vi.fn(),
  call: vi.fn(),
  push: vi.fn(),
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

vi.mock('@/utils/officeEngine', () => ({ useOfficeEngine: mocks.useOfficeEngine }))
vi.mock('frappe-ui', () => ({
  Button: { render: () => null },
  call: mocks.call,
  toast: mocks.toast,
}))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: mocks.push }) }))

import Page from './OpenDocDocumentOffice.vue'

const driveFiles = [
  { name: 'A-1', file_name: 'Alpha.docx', file_size: 12 },
  { name: 'B-1', file_name: 'Beta.docx', file_size: 20 },
]

function makeEngine() {
  return {
    info: ref(null),
    loading: ref(false),
    saving: ref(false),
    dirty: ref(false),
    ready: ref(false),
    error: ref(''),
    conflict: ref(false),
    notice: ref(''),
    frameSrc: ref(''),
    frameReady: ref(true),
    title: ref(''),
    statusText: ref(''),
    loadingLabel: ref('Starting the editor…'),
    canWrite: ref(true),
    open: vi.fn().mockResolvedValue(undefined),
    save: vi.fn(),
    command: vi.fn(),
    reload: vi.fn(),
    mount: vi.fn(),
    unmount: vi.fn(),
  }
}

let engine: ReturnType<typeof makeEngine>
let options: Record<string, any>

function mountPage(props: Record<string, unknown> = {}) {
  const host = document.createElement('div')
  document.body.appendChild(host)
  const app = createApp(
    defineComponent({ setup: () => () => h(Page, props) }),
  )
  app.mount(host)
  return { app, host }
}

/** jsdom gives a framed page an empty document; author its body explicitly. */
function frameDocument(iframe: HTMLIFrameElement): Document {
  const doc = iframe.contentDocument!
  doc.open()
  doc.write('<!doctype html><html><body></body></html>')
  doc.close()
  return doc
}

/** Populate the frame's present-style backstage, as OpenPresentHome does. */
function paintPresentBackstage(doc: Document) {
  doc.body.innerHTML = `
    <div class="rb-backstage">
      <div class="rb-rail"><button class="rb-rail-item" data-rail="new">New</button><button class="rb-rail-item is-on" data-rail="file.open">Open</button></div>
      <div class="rb-pane">
        <section class="rb-page" data-page="open"><h1 class="rb-page-title">Open</h1></section>
      </div>
    </div>`
}

beforeEach(() => {
  engine = makeEngine()
  options = {} as Record<string, any>
  mocks.useOfficeEngine.mockReset()
  mocks.call.mockReset()
  mocks.push.mockReset()
  mocks.toast.error.mockReset()
  mocks.useOfficeEngine.mockImplementation((received: Record<string, any>) => {
    options = received
    return engine
  })
  mocks.call.mockImplementation((method: string) => {
    if (method === 'suite.drive.api.office.list_files') return Promise.resolve(driveFiles)
    if (method === 'suite.drive.api.office.create') {
      return Promise.resolve({ name: 'NEW-1', file_name: 'Untitled.docx' })
    }
    return Promise.resolve({})
  })
  // No build manifest: the page must fall back to the unversioned editor.html.
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('no manifest')))
  document.body.innerHTML = ''
})

describe('OpenDocDocumentOffice engine wiring', () => {
  it('opens a DOCX through useOfficeEngine with Present\'s transport', async () => {
    const { app } = mountPage({ id: 'FILE-1', slug: 'notes' })
    await nextTick()

    expect(mocks.useOfficeEngine).toHaveBeenCalledTimes(1)
    expect(options).toMatchObject({
      id: 'FILE-1',
      engineRoot: '/assets/suite/unified/opendoc',
      framePage: 'editor.html',
      saveEndpoint: 'suite.drive.api.unified.save_docx',
      formats: ['docx'],
      mime: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      label: 'DOCX',
      noun: 'document',
    })
    expect(options.frameQuery).toContain('hostIo=1')
    expect(options.frameQuery).not.toContain('suiteLanding')
    expect(engine.mount).toHaveBeenCalledTimes(1)
    expect(engine.open).toHaveBeenCalledTimes(1)

    app.unmount()
    expect(engine.unmount).toHaveBeenCalledTimes(1)
  })

  it('boots the landing straight into the engine File page', async () => {
    const { app, host } = mountPage()
    await vi.waitFor(() => expect(engine.frameSrc.value).toContain('/editor.html'))

    for (const flag of ['hostIo=1', 'start=file', 'suiteLanding=1', 'blank=1']) {
      expect(options.frameQuery).toContain(flag)
    }
    expect(host.querySelector('iframe')).not.toBeNull()
    expect(engine.open).not.toHaveBeenCalled()
    expect(engine.loading.value).toBe(false)

    app.unmount()
  })
})

describe('OpenDocDocumentOffice landing Drive list', () => {
  it('injects Drive rows into the engine Open pane and routes actions back', async () => {
    const { app, host } = mountPage()
    await vi.waitFor(() => expect(host.querySelector('iframe')).not.toBeNull())

    const iframe = host.querySelector('iframe') as HTMLIFrameElement
    const doc = frameDocument(iframe)
    paintPresentBackstage(doc)
    iframe.dispatchEvent(new Event('load'))
    await nextTick()
    await nextTick()

    expect(doc.querySelector('.rb-page-title')?.textContent).toBe('Open')
    const rows = [...doc.querySelectorAll('#suite-drive-open button')]
    expect(rows.map((button) => button.querySelector('.rb-item-label')?.textContent)).toEqual([
      'Browse',
      'Alpha.docx',
      'Beta.docx',
    ])
    const newButton = doc.querySelector('[data-rail="new"]') as HTMLButtonElement
    expect(newButton).toBeTruthy()

    rows[1].click()
    expect(mocks.push).toHaveBeenCalledWith({
      name: 'writer-docx',
      params: { id: 'A-1', slug: 'Alpha' },
    })

    newButton.click()
    await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledWith({
      name: 'writer-docx',
      params: { id: 'NEW-1', slug: 'Untitled' },
    }))
    expect(mocks.call).toHaveBeenCalledWith('suite.drive.api.office.create', { kind: 'docx' })

    app.unmount()
  })

  it('also fills OpenDoc\'s own File page when the present pane is absent', async () => {
    const { app, host } = mountPage()
    await vi.waitFor(() => expect(host.querySelector('iframe')).not.toBeNull())

    const iframe = host.querySelector('iframe') as HTMLIFrameElement
    const doc = frameDocument(iframe)
    const detail = doc.createElement('div')
    detail.id = 'filePageDetail'
    const back = doc.createElement('button')
    back.id = 'filePageBack'
    doc.body.append(back, detail)
    iframe.dispatchEvent(new Event('load'))
    await nextTick()
    await nextTick()

    expect(
      [...detail.querySelectorAll('#suite-drive-open button')].map(
        (b) => b.querySelector('.rb-item-label')?.textContent,
      ),
    ).toEqual(['Browse', 'Alpha.docx', 'Beta.docx'])
    expect(back.style.display).toBe('none')

    app.unmount()
  })
})
