import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, ref } from 'vue'

const mocks = vi.hoisted(() => ({
  resolveEngineFrameSrc: vi.fn(),
  useOfficeDriveList: vi.fn(),
  useOfficeDeviceOpen: vi.fn(),
  push: vi.fn(),
  toast: { success: vi.fn(), error: vi.fn() },
}))

vi.mock('frappe-ui', () => ({
  Button: { render: () => null },
  call: vi.fn(),
  toast: mocks.toast,
}))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: mocks.push }) }))
vi.mock('@/utils/officeEngine', () => ({ resolveEngineFrameSrc: mocks.resolveEngineFrameSrc }))
vi.mock('@/utils/officeDrive', () => ({
  useOfficeDriveList: mocks.useOfficeDriveList,
  useOfficeDeviceOpen: mocks.useOfficeDeviceOpen,
}))
vi.mock('./EditorAiHost.vue', () => ({ default: { render: () => null } }))
vi.mock('./EditorLoading.vue', () => ({ default: { render: () => null } }))

import Page from './EditorLanding.vue'

const driveFiles = [
  { name: 'A-1', file_name: 'Alpha.docx', file_size: 12 },
  { name: 'B-1', file_name: 'Beta.docx', file_size: 2048 },
]

function mountPage() {
  const host = document.createElement('div')
  document.body.appendChild(host)
  const app = createApp(defineComponent({
    setup: () => () => h(Page, {
      editor: 'writer',
      name: 'Writer',
      engineRoot: '/assets/suite/unified/opendoc',
      frameQuery: '?start=file',
      documentRoute: 'writer-docx',
      createKind: 'docx',
      noun: 'document',
      fileHint: 'Open a Word document from Drive.',
      fileIcon: 'document',
      sandbox: 'allow-scripts allow-same-origin',
    }),
  }))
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

beforeEach(() => {
  mocks.resolveEngineFrameSrc.mockReset()
  mocks.useOfficeDriveList.mockReset()
  mocks.useOfficeDeviceOpen.mockReset()
  mocks.push.mockReset()
  mocks.resolveEngineFrameSrc.mockResolvedValue('/editor.html')
  mocks.useOfficeDriveList.mockReturnValue({
    files: ref(driveFiles),
    refresh: vi.fn().mockResolvedValue(undefined),
    startAutoSync: vi.fn(),
  })
  mocks.useOfficeDeviceOpen.mockReturnValue({
    accept: '.docx',
    uploading: ref(false),
    openFromDevice: vi.fn(),
  })
  document.body.innerHTML = ''
})

describe('EditorLanding Open page', () => {
  it('draws a blue plain-folder device row and blue file icons without green', async () => {
    const { app, host } = mountPage()
    await vi.waitFor(() => expect(host.querySelector('iframe')).not.toBeNull())

    const iframe = host.querySelector('iframe') as HTMLIFrameElement
    const doc = frameDocument(iframe)
    doc.body.innerHTML = `
      <div class="rb-backstage">
        <div class="rb-rail">
          <button class="rb-rail-item" data-rail="new">New</button>
          <button class="rb-rail-item is-on" data-rail="file.open" aria-current="true">Open</button>
        </div>
        <div class="rb-pane">
          <section class="rb-page" data-page="open"><h1 class="rb-page-title">Open</h1></section>
        </div>
      </div>`
    iframe.dispatchEvent(new Event('load'))
    await nextTick()
    await nextTick()

    const rows = [...doc.querySelectorAll('#suite-drive-open button')]
    expect(rows.map((button) => button.querySelector('.rb-item-label')?.textContent)).toEqual([
      'Open from this device',
      'Alpha.docx',
      'Beta.docx',
    ])

    const deviceIcon = rows[0].querySelector('svg')
    expect(deviceIcon?.querySelector('use')).toBeNull()
    expect(deviceIcon?.querySelector('path')).not.toBeNull()
    expect(deviceIcon?.getAttribute('style') || '').not.toContain('0b6b3a')
    expect(rows.slice(1).map((row) => row.querySelector('use')?.getAttribute('href'))).toEqual([
      '#fi-document',
      '#fi-document',
    ])

    const style = doc.getElementById('suite-drive-open-style')
    expect(style?.textContent).toContain('--suite-open-blue: #315d86')
    expect(style?.textContent).toContain('color-mix')
    expect(style?.textContent).toContain('.file-page-inner')
    expect(style?.textContent).not.toContain('#0b6b3a')

    app.unmount()
  })
})
