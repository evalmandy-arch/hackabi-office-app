import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, ref } from 'vue'

// The page under test is a thin host: everything that talks to the engine or
// to Drive is mocked, so the assertions below are about the wiring this page
// owns -- which engine it opens, which query it boots, and what it draws into
// the engine's File page.
const mocks = vi.hoisted(() => ({
  useOfficeEngine: vi.fn(),
  call: vi.fn(),
  getMethodCached: vi.fn(),
  push: vi.fn(),
  onBeforeRouteLeave: vi.fn(),
  confirmLeave: vi.fn().mockResolvedValue(true),
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
  useFileUpload: () => ({ upload: vi.fn().mockResolvedValue({ name: 'N-1', file_name: 'New.docx' }) }),
}))

vi.mock('@/utils/officeEngine', () => ({ useOfficeEngine: mocks.useOfficeEngine }))
vi.mock('@/utils/confirmLeave', () => ({ confirmLeave: mocks.confirmLeave }))
vi.mock('@/utils/get', () => ({ getMethodCached: mocks.getMethodCached }))
vi.mock('frappe-ui', () => ({
  Button: { render: () => null },
  call: mocks.call,
  toast: mocks.toast,
  useFileUpload: mocks.useFileUpload,
}))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: mocks.push }),
  onBeforeRouteLeave: mocks.onBeforeRouteLeave,
}))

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
  mocks.getMethodCached.mockReset()
  mocks.push.mockReset()
  mocks.confirmLeave.mockReset()
  mocks.confirmLeave.mockResolvedValue(true)
  mocks.onBeforeRouteLeave.mockReset()
  mocks.toast.error.mockReset()
  mocks.useOfficeEngine.mockImplementation((received: Record<string, any>) => {
    options = received
    return engine
  })
  mocks.getMethodCached.mockImplementation(() => Promise.resolve(driveFiles))
  mocks.call.mockImplementation((method: string) => {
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
    const { app, host } = mountPage({ id: 'FILE-1', slug: 'notes' })
    engine.frameSrc.value = '/editor.html'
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
    // Present grants modals so File ▸ Print is not silently ignored.
    expect(host.querySelector('iframe')?.getAttribute('sandbox')).toContain('allow-modals')
    expect(mocks.onBeforeRouteLeave).toHaveBeenCalledTimes(1)
    const guard = mocks.onBeforeRouteLeave.mock.calls[0][0] as () => Promise<boolean>
    engine.dirty.value = false
    expect(await guard()).toBe(true)
    expect(mocks.confirmLeave).not.toHaveBeenCalled()
    engine.dirty.value = true
    mocks.confirmLeave.mockResolvedValueOnce(false)
    expect(await guard()).toBe(false)
    expect(mocks.confirmLeave).toHaveBeenCalledTimes(1)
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
      'Open from this device',
      'Alpha.docx',
      'Beta.docx',
    ])
    // SVG icons, not Writer's old text ligatures: a plain folder for the
    // device row and Sheets' grid sprite for each Drive file.
    const icons = rows.map((button) => button.querySelector('svg'))
    expect(icons[0]?.querySelector('use')).toBeNull()
    expect(icons[0]?.querySelector('path')).not.toBeNull()
    expect(icons.slice(1).map((icon) => icon?.querySelector('use')?.getAttribute('href'))).toEqual([
      '#fi-grid',
      '#fi-grid',
    ])
    expect(rows.map((button) => button.querySelector('.rb-item-desc')?.textContent)).toEqual([
      'Add a Word document to Drive and open it.',
      '12 B',
      '20 B',
    ])
    // The host supplies the measurements and the shared vivid-blue rail.
    const style = doc.getElementById('suite-drive-open-style')
    expect(style?.textContent).toContain('.rb-page-item.suite-drive-row')
    expect(style?.textContent).toContain('15.75rem')
    expect(style?.textContent).toContain('--suite-open-blue: #2563eb')
    expect(style?.textContent).toContain('background: var(--suite-open-blue)')
    expect(style?.textContent).not.toContain('#0b6b3a')
    expect(style?.textContent).not.toContain('#315d86')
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
    ).toEqual(['Open from this device', 'Alpha.docx', 'Beta.docx'])
    expect(back.style.display).toBe('none')

    app.unmount()
  })
})

describe('OpenDocDocumentOffice document route', () => {
  it('keeps File ▸ Open and New Drive-backed while a document is open', async () => {
    const { app, host } = mountPage({ id: 'FILE-1' })
    engine.frameSrc.value = '/editor.html'
    await nextTick()

    const iframe = host.querySelector('iframe') as HTMLIFrameElement
    const doc = frameDocument(iframe)
    doc.body.innerHTML = `
      <div id="filePageBody">
        <button data-rail="file.open">Open</button>
        <button data-rail="new">New</button>
      </div>
      <div id="filePageDetail"></div>
      <button id="filePageBack">Back</button>`
    iframe.dispatchEvent(new Event('load'))
    await nextTick()
    await nextTick()

    // The engine's own Open pane is left alone until Open is chosen; the back
    // control stays available on a document route.
    expect(doc.querySelector('#suite-drive-open')).toBeNull()
    expect((doc.getElementById('filePageBack') as HTMLElement).style.display).toBe('')

    ;(doc.querySelector('[data-rail="file.open"]') as HTMLElement).click()
    await vi.waitFor(() => expect(doc.querySelectorAll('#suite-drive-open button')).toHaveLength(3))
    const rows = [...doc.querySelectorAll('#suite-drive-open button')]
    expect(rows.map((b) => b.querySelector('.rb-item-label')?.textContent)).toEqual([
      'Open from this device', 'Alpha.docx', 'Beta.docx',
    ])
    expect(mocks.push).not.toHaveBeenCalled()

    rows[1].click()
    expect(mocks.push).toHaveBeenCalledWith({
      name: 'writer-docx', params: { id: 'A-1', slug: 'Alpha' },
    })

    ;(doc.querySelector('[data-rail="new"]') as HTMLElement).click()
    await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledWith({
      name: 'writer-docx', params: { id: 'NEW-1', slug: 'Untitled' },
    }))

    app.unmount()
  })
})
