<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-surface-white">
    <div class="relative flex-1 overflow-hidden">
      <iframe
        v-if="frameSrc"
        ref="frameEl"
        class="h-full w-full border-0 transition-opacity duration-200"
        :class="frameReady ? 'opacity-100' : 'opacity-0'"
        title="OpenDocument editor"
        :sandbox="sandbox"
        :src="frameSrc"
        @load="onFrameLoad"
      />
      <div
        v-if="conflict"
        class="absolute inset-x-0 top-0 z-10 flex items-center justify-between gap-3 border-b border-outline-amber-1 bg-surface-amber-1 px-4 py-2 text-sm text-ink-amber-7"
      >
        <span>Someone else saved this document. Your edits are still here, but they cannot be written over theirs.</span>
        <Button variant="solid" @click="reload">Reload latest</Button>
      </div>
      <MobileQuickView
        v-if="quickView && props.id"
        :id="props.id"
        :label="info?.file_name || ''"
        @edit="startEditing"
      />
      <EditorLoading :loading="loading" :label="displayedLoadingLabel" />
      <div
        v-if="error"
        class="absolute inset-0 grid place-items-center bg-surface-white p-6 text-center"
      >
        <div class="max-w-md space-y-2">
          <div class="text-base font-medium text-ink-gray-9">This document could not be opened</div>
          <div class="text-sm text-ink-gray-6">{{ error }}</div>
          <Button variant="outline" @click="reload">Try again</Button>
        </div>
      </div>
      <OfflineStatus
        :notice="notice"
        :queued="offlineQueued"
        :conflict="conflict"
        @sync="syncQueue"
      />
      <EditorAiHost
        :id="props.id || ''"
        :name="info?.file_name || ''"
        editor="writer"
        :can-write="canWrite"
        :write="write"
        :read="readContext"
      />
      <input
        ref="deviceInput"
        type="file"
        class="hidden"
        :accept="deviceAccept"
        @change="onDeviceFile"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { Button, call, toast } from 'frappe-ui'
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { onBeforeRouteLeave, useRouter } from 'vue-router'

import { hideEngineAiSettings } from '@/utils/engineAiUi'
import { useOfficeDeviceOpen, useOfficeDriveList } from '@/utils/officeDrive'
import EditorAiHost from '@/components/office/EditorAiHost.vue'
import EditorLoading from '@/components/office/EditorLoading.vue'
import MobileQuickView from '@/components/office/MobileQuickView.vue'
import { isEditForced, shouldUseQuickView } from '@/utils/mobileQuickView'
import OfflineStatus from '@/components/office/OfflineStatus.vue'
import { RAIL_STYLE } from '@/components/office/openPageStyle'
import { confirmLeave } from '@/utils/confirmLeave'
import { useOfficeEngine } from '@/utils/officeEngine'

/**
 * DOCX host for OpenDoc over the SAME `suiteOffice` postMessage transport that
 * Present uses (`useOfficeEngine` + `hosts/opendoc/suite-host.js`). The Vue page
 * still owns credentials and storage: it reads the bytes from Drive, pushes them
 * into the frame, and POSTs whatever comes back to `save_docx`. The engine frame
 * never sees a token or a Drive permission.
 *
 * Mounted with an `id` this is the document page. Mounted without one (`writer-home`)
 * it is the app landing: the frame boots straight to its File page and this page
 * draws Drive's Word documents into that page's Open surface. Present's landing
 * (`OpenPresentHome.vue`) is the reference for that DOM shape; OpenDoc's own File
 * page (`#filePageDetail`) is accepted as a fallback.
 */

interface DriveEntry {
  name: string
  file_name: string
  modified?: string
  file_size?: number
}

interface CollabVersion {
  id: string
  revision: number
  createdAt: number
  author: { id: string; name: string }
  name?: string
  kind: string
}

interface CollabWindow extends Window {
  OPENDOC_COLLABORATION?: {
    credentialsFor(args: { room: string }): Promise<{ grant: string }>
    createShare(args: { bytes: Uint8Array; name: string; format?: string }): Promise<{ room: string; documentUrl: string; revision: number }>
    snapshotFor(args: { minimumRevision: number }): Promise<{ bytes: Uint8Array; revision: number }>
    publishSnapshot(args: { revision: number; bytes: Uint8Array }): Promise<void>
    listVersions(args: { before?: string; limit: number }): Promise<{ versions: CollabVersion[]; more: boolean }>
    saveVersion(args: { revision: number; name?: string; bytes: Uint8Array }): Promise<{ id: string; revision: number }>
    versionBytes(args: { id: string }): Promise<{ bytes: Uint8Array; revision: number }>
  }
}

const props = defineProps<{ id?: string; slug?: string }>()
const router = useRouter()
const frameEl = ref<HTMLIFrameElement | null>(null)
const isLanding = computed(() => !props.id)

const ENGINE_ROOT = '/assets/suite/unified/opendoc'
const DOCX_MIME = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
// Present's frame grants `allow-modals` too: OpenDoc's File ▸ Print calls
// `window.print()`, which a sandbox without it silently ignores. The same
// origin frame is ours, so this does not widen access to the host page.
const sandbox = 'allow-scripts allow-same-origin allow-modals'

// `hostIo=1` grants the engine's host-only `host.io.open`/`host.io.export`
// commands; the landing additionally asks it to pick the File tab and to skip
// its demo document (`blank=1`), which this deployment does not ship.
const baseQuery = `?mode=owner&chrome=-brand&hostIo=1&hostOrigin=${encodeURIComponent(window.location.origin)}`
const frameQuery = isLanding.value
  ? `${baseQuery}&start=file&suiteLanding=1&blank=1`
  : baseQuery

const {
  loading,
  error,
  conflict,
  dirty,
  notice,
  offlineQueued,
  syncQueue,
  info,
  canWrite,
  write,
  readContext,
  frameSrc,
  frameReady,
  ready,
  loadingLabel,
  open,
  reload,
  mount,
  unmount,
} = useOfficeEngine(
  {
    id: props.id || '',
    engineRoot: ENGINE_ROOT,
    framePage: 'editor.html',
    frameQuery,
    saveEndpoint: 'suite.drive.api.unified.save_docx',
    formats: ['docx'],
    mime: DOCX_MIME,
    label: 'DOCX',
    noun: 'document',
  },
  frameEl,
)

/** File ▸ Open and File ▸ New are router pushes now, so they cross the same
 *  unsaved-edits boundary as any other navigation away from a Drive document. */
onBeforeRouteLeave(async () => !dirty.value || confirmLeave())

const displayedLoadingLabel = computed(() =>
  isLanding.value
    ? (frameReady.value ? 'Opening Writer…' : 'Starting Writer…')
    : loadingLabel.value,
)

const {
  files: driveFiles,
  refresh: loadDriveFiles,
  startAutoSync,
} = useOfficeDriveList('writer')
const deviceInput = ref<HTMLInputElement | null>(null)

/** The landing starts on the Drive-backed Open pane. A document route starts on
 *  the engine's own File pane: only an explicit Open click hands it to Drive. */
let drivePaneRequested = isLanding.value
let openInitiallySelected = false
let injectTimer: number | null = null
let observer: MutationObserver | null = null

function slugFor(name: string) {
  return String(name || '')
    .replace(/\.[^.]+$/, '')
    .replace(/[^a-zA-Z0-9._-]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60)
}

function openDriveEntry(entry: DriveEntry | { id?: string; name?: string; file_name?: string }) {
  const id = (entry as any).name || (entry as any).id
  if (!id) return
  const fileName = (entry as any).file_name || ''
  router.push({ name: 'writer-docx', params: { id, slug: slugFor(fileName) } })
}

async function createDriveDocument() {
  try {
    const result = await call('suite.drive.api.office.create', { kind: 'docx' }) as any
    if (result?.name) {
      router.push({ name: 'writer-docx', params: { id: result.name, slug: slugFor(result.file_name || '') } })
    } else if (result?.url) {
      window.location.assign(result.url)
    }
  } catch (cause) {
    toast.error(cause instanceof Error ? cause.message : 'Could not create the document.')
  }
}

const { accept: deviceAccept, openFromDevice } = useOfficeDeviceOpen('writer', async (entry) => {
  await loadDriveFiles()
  toast.success(`${entry.file_name} added to Drive`)
  openDriveEntry(entry)
})

function onDeviceFile(event: Event) {
  const input = event.target as HTMLInputElement
  const picked = input.files?.[0]
  input.value = ''
  void openFromDevice(picked).catch((cause) => {
    toast.error(cause instanceof Error ? cause.message : 'Could not open that file.')
  })
}

/**
 * The `suiteOffice` bridge carries document bytes, access mode and commands,
 * but NOT collaboration: OpenDoc's `collab.share` command still reads
 * `globalThis.OPENDOC_COLLABORATION` inside the frame. It is read on first use,
 * so injecting it on `@load` is enough, and it has to stay for the engine's
 * Share button to work. No document (landing) means no share to back.
 */
const collabProvider = (): NonNullable<CollabWindow['OPENDOC_COLLABORATION']> => ({
  async credentialsFor({ room }) {
    const match = /^(?:https?|wss?):\/\/[^/]+\/collab\/rooms\/([A-Za-z0-9_-]+)/i.exec(room)
    if (!match) throw new Error('Collaboration room has an unexpected URL.')
    const fileId = match[1]
    const response = await fetch(`/collab/rooms/${encodeURIComponent(fileId)}/grant`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'X-Frappe-CSRF-Token': (window as Window & { csrf_token?: string }).csrf_token || '' },
    })
    if (!response.ok) throw new Error(`Could not issue collaboration grant (${response.status}).`)
    return { grant: (await response.text()).trim() }
  },

  async createShare({ bytes, format, name }) {
    const params = new URLSearchParams({ file: String(props.id) })
    if (format) params.set('format', format)
    if (name) params.set('name', name)
    const response = await fetch(`/collab/api/shares?${params}`, {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/octet-stream',
        'X-Frappe-CSRF-Token': (window as Window & { csrf_token?: string }).csrf_token || '',
      },
      body: bytes.slice(),
    })
    if (!response.ok) {
      let message = `Could not create the collaboration link (${response.status}).`
      try {
        const payload = await response.json() as { error?: string }
        if (payload?.error) message = payload.error
      } catch { /* keep the generic message */ }
      throw new Error(message)
    }
    return (await response.json()) as { room: string; documentUrl: string; revision: number }
  },

  async snapshotFor({ minimumRevision }) {
    const response = await fetch(`/collab/api/shares/${encodeURIComponent(String(props.id))}/snapshot`, {
      credentials: 'include',
      headers: { Accept: 'application/json' },
      cache: 'no-store',
    })
    if (!response.ok) throw new Error(`Could not load the collaboration snapshot (${response.status}).`)
    const revision = Number(response.headers.get('X-Document-Revision'))
    if (Number.isFinite(revision) && revision < Number(minimumRevision)) {
      throw new Error('The shared checkpoint is behind; retry the join.')
    }
    const bytes = await response.arrayBuffer()
    return { bytes: new Uint8Array(bytes), revision: Number.isFinite(revision) ? revision : 0 }
  },

  async publishSnapshot({ revision, bytes }) {
    const response = await fetch(`/collab/api/shares/${encodeURIComponent(String(props.id))}/snapshot?revision=${encodeURIComponent(String(revision))}`, {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/octet-stream',
        'X-Frappe-CSRF-Token': (window as Window & { csrf_token?: string }).csrf_token || '',
      },
      body: bytes.slice(),
    })
    if (!response.ok) throw new Error(`Could not publish the collaboration checkpoint (${response.status}).`)
  },

  async listVersions({ before, limit }) {
    const params = new URLSearchParams()
    params.set('limit', String(limit))
    if (before) params.set('before', before)
    const response = await fetch(`/collab/api/shares/${encodeURIComponent(String(props.id))}/versions?${params}`, {
      credentials: 'include',
      cache: 'no-store',
    })
    if (!response.ok) throw new Error(`Could not list collaboration versions (${response.status}).`)
    return (await response.json()) as { versions: CollabVersion[]; more: boolean }
  },

  async saveVersion({ revision, name, bytes }) {
    const params = new URLSearchParams({ revision: String(revision) })
    if (name) params.set('name', name)
    const response = await fetch(`/collab/api/shares/${encodeURIComponent(String(props.id))}/versions?${params}`, {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/octet-stream',
        'X-Frappe-CSRF-Token': (window as Window & { csrf_token?: string }).csrf_token || '',
      },
      body: bytes.slice(),
    })
    if (!response.ok) throw new Error(`Could not save a collaboration version (${response.status}).`)
    return (await response.json()) as { id: string; revision: number }
  },

  async versionBytes({ id }) {
    const response = await fetch(`/collab/api/shares/${encodeURIComponent(String(props.id))}/versions/${encodeURIComponent(id)}`, {
      credentials: 'include',
      cache: 'no-store',
    })
    if (!response.ok) throw new Error(`Could not load that version (${response.status}).`)
    const revision = Number(response.headers.get('X-Document-Revision'))
    const bytes = await response.arrayBuffer()
    return { bytes: new Uint8Array(bytes), revision: Number.isFinite(revision) ? revision : 0 }
  },
})

function injectCollaboration() {
  const win = frameEl.value?.contentWindow as CollabWindow | null
  if (!win || !props.id) return
  try {
    win.OPENDOC_COLLABORATION = collabProvider()
  } catch (cause) {
    console.warn('Could not inject the collaboration provider', cause)
  }
}

/** Resolve a build-pinned URL; remember the build for offline boots. */
async function resolveLandingSrc(): Promise<string> {
  const key = `suite:engine-build:${ENGINE_ROOT}`
  let build = ''
  try {
    const response = await fetch(`${ENGINE_ROOT}/current.json`, { cache: 'no-store' })
    if (response.ok) {
      const manifest = (await response.json()) as { build?: unknown }
      if (typeof manifest.build === 'string' && /^[0-9a-z]{6,64}$/i.test(manifest.build)) {
        build = manifest.build
        try { localStorage.setItem(key, build) } catch { /* best effort */ }
      }
    }
  } catch {
    // Offline: use the most recently resolved build.
  }
  if (!build) {
    try { build = localStorage.getItem(key) || '' } catch { build = '' }
  }
  if (build) return `${ENGINE_ROOT}/${build}/editor.html${frameQuery}`
  return `${ENGINE_ROOT}/editor.html${frameQuery}`
}

async function waitForFilePage(timeoutMs = 180000): Promise<void> {
  const started = Date.now()
  while (!frameReady.value) {
    if (error.value) throw new Error(error.value)
    if (Date.now() - started > timeoutMs) {
      throw new Error(
        'The editor engine did not finish starting. The first load downloads about 13 MB, '
        + 'so check the connection and try again.',
      )
    }
    await new Promise((resolve) => setTimeout(resolve, 150))
  }
}

async function openLanding(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    await loadDriveFiles()
    frameSrc.value = await resolveLandingSrc()
    // `ready` from the suiteOffice bridge is the engine saying its host session
    // (and therefore its File page) is live.
    await waitForFilePage()
    await nextTick()
    applyFilePage()
    injectDriveIntoOpenPane()
    ready.value = true
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Unable to start Writer'
  } finally {
    loading.value = false
  }
}

/** Present shows the File backstage and its Open pane. The rail is claimed on
 *  every route: with a document open, the engine's own Open and New rows open a
 *  local picker and a local template, and the host's next Save would write
 *  those bytes into the Drive file the visitor started from. Only the landing
 *  hides the back control (there is no editor behind it) and pre-selects Open. */
function applyFilePage() {
  const doc = frameEl.value?.contentDocument
  if (!doc) return
  try {
    // Present's rail is `.rb-rail-item`; OpenDoc's is `.file-rail-item`. The
    // engine's row runs `file.open`, which is the visitor's local file picker —
    // a Suite frame has no local file to pick. Select it visually and show the
    // Drive-backed list instead; intercept its click before the engine handles
    // it so the row can never open a blocked picker.
    const openItem = (doc.querySelector('[data-rail="file.open"]') ||
      Array.from(doc.querySelectorAll('.rb-rail-item, .file-rail-item')).find(
        (b) => (b.textContent || '').trim() === 'Open',
      )) as HTMLElement | undefined
    // Only claim the pane on the FIRST paint. Re-selecting Open on every
    // retry used to overwrite Info, Export, Print, Share and Options the
    // moment somebody clicked them.
    if (isLanding.value && openItem && !openInitiallySelected) {
      openInitiallySelected = true
      openItem.setAttribute('aria-current', 'true')
    }

    // The engine binds its own click handler on each rail row. A handler on the
    // row itself runs in registration order, so `stopPropagation` there cannot
    // beat the engine's earlier listener — the local file picker still opened.
    // Bind on the rail (an ancestor) in the capture phase instead: that runs
    // before the target's listeners and can take over both host-owned rows.
    const rail = (openItem?.parentElement ||
      doc.getElementById('filePageBody') ||
      doc.body) as HTMLElement
    if (!rail.dataset.suiteClickBound) {
      rail.dataset.suiteClickBound = '1'
      rail.addEventListener(
        'click',
        (event) => {
          const target = event.target as HTMLElement
          const newRow = target.closest('[data-rail="new"]') as HTMLElement | null
          if (newRow) {
            event.preventDefault()
            event.stopPropagation()
            drivePaneRequested = false
            void createDriveDocument()
            return
          }
          const openRow = target.closest('[data-rail="file.open"]') as HTMLElement | null
          if (openRow) {
            event.preventDefault()
            event.stopPropagation()
            drivePaneRequested = true
            for (const current of doc.querySelectorAll('[aria-current="true"]')) {
              current.setAttribute('aria-current', 'false')
            }
            openRow.setAttribute('aria-current', 'true')
            // A document route never called `openLanding`, so its Drive list
            // has not been fetched. Refresh on every Open click: the list the
            // visitor sees must be the current one, on either route.
            void loadDriveFiles().then(() => injectDriveIntoOpenPane())
            return
          }
          // Any other File row hands the pane back to the engine.
          if (target.closest('.file-rail-item, .rb-rail-item')) drivePaneRequested = false
        },
        true,
      )
    }

    const back = (doc.querySelector('.rb-back') || doc.getElementById('filePageBack')) as HTMLElement | null
    // With a document open the back control is the way out of the Open pane;
    // only the landing has nowhere to go back to.
    if (back && isLanding.value) back.style.display = 'none'
  } catch {
    // best effort: the engine's chrome may not be painted yet
  }
}

/** OpenCalc's `driveIcon`, reproduced here because the host cannot import a
 *  private function from `hosts/opencalc/editor-host.js`. The sprite id is the
 *  only difference between a rail icon and a file-row icon. `folder` is drawn
 *  inline: the Writer sprite has no plain closed-folder symbol (only
 *  `folder_open`), and the device row must show a folder, not an open one. */
function openPageIcon(doc: Document, id: string): SVGElement {
  const svg = doc.createElementNS('http://www.w3.org/2000/svg', 'svg')
  svg.setAttribute('viewBox', '0 0 20 20')
  svg.setAttribute('width', '20')
  svg.setAttribute('height', '20')
  svg.setAttribute('aria-hidden', 'true')
  svg.setAttribute('class', 'rb-ico')
  if (id === 'folder') {
    const path = doc.createElementNS('http://www.w3.org/2000/svg', 'path')
    path.setAttribute(
      'd',
      'M2.5 5.5A1.5 1.5 0 0 1 4 4h3.09c.4 0 .78.16 1.06.44L9.7 6h6.8A1.5 1.5 0 0 1 18 7.5v7a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 2 14.5z',
    )
    path.setAttribute('fill', 'currentColor')
    svg.appendChild(path)
    return svg
  }
  const use = doc.createElementNS('http://www.w3.org/2000/svg', 'use')
  use.setAttribute('href', `#fi-${id}`)
  svg.appendChild(use)
  return svg
}

/** Drive's byte count in the engine's own size vocabulary (OpenCalc's
 *  `sizeText`), so a recent row reads the same in Writer and Sheets. */
function formatSize(bytes?: number): string {
  const size = Number(bytes) || 0
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${Math.round(size / 1024)} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}

/** One row in the Open page. `icon` is a sprite id (`grid`) or the inline
 *  `folder`, named as OpenCalc's `driveRow` names its icons. */
function openPageRow(
  doc: Document,
  icon: string,
  label: string,
  desc: string,
  onClick: () => void,
): HTMLButtonElement {
  const button = doc.createElement('button')
  button.type = 'button'
  button.className = 'rb-page-item suite-drive-row'
  const text = doc.createElement('span')
  text.className = 'rb-item-text'
  const name = doc.createElement('span')
  name.className = 'rb-item-label'
  name.textContent = label
  const detail = doc.createElement('span')
  detail.className = 'rb-item-desc'
  detail.textContent = desc
  text.append(name, detail)
  button.append(openPageIcon(doc, icon), text)
  button.addEventListener('click', onClick)
  return button
}

function renderPresentOpenPage(
  doc: Document,
  page: HTMLElement,
  onOpen: (entry: DriveEntry) => void,
  onDevice: () => void,
): void {
  page.replaceChildren()
  const title = doc.createElement('h1')
  title.className = 'rb-page-title'
  title.textContent = 'Open'

  const section = doc.createElement('div')
  section.id = 'suite-drive-open'
  section.className = 'rb-section'

  // Sheets' Open page has exactly one row above Recent: the device row. A
  // separate Browse row duplicated the Recent list and is gone.
  const actions = doc.createElement('div')
  actions.className = 'rb-page-list'
  actions.appendChild(
    openPageRow(doc, 'folder', 'Open from this device', 'Add a Word document to Drive and open it.', onDevice),
  )
  section.appendChild(actions)

  const recent = doc.createElement('h2')
  recent.className = 'rb-section-title'
  recent.textContent = 'Recent'
  section.appendChild(recent)

  const list = doc.createElement('div')
  list.className = 'rb-page-list'
  for (const file of driveFiles.value) {
    list.appendChild(
      openPageRow(
        doc,
        'grid',
        file.file_name || file.name || 'Untitled',
        formatSize(file.file_size),
        () => onOpen(file),
      ),
    )
  }
  if (!driveFiles.value.length) {
    const empty = doc.createElement('p')
    empty.textContent = 'No documents in Drive yet.'
    empty.style.margin = '12px 0 0'
    empty.style.color = 'var(--ink-gray-5, #666)'
    list.appendChild(empty)
  }
  section.appendChild(list)
  page.append(title, section)
}

/** The engine ships its backstage CSS inside a built asset, not in this repo,
 *  so the host supplies the few measurements that must agree with Sheets:
 *  the rail column, the page padding, the row box and the title/label scale.
 *  Both selectors are covered because Present's markup is `.rb-*` while
 *  OpenDoc's own File page is `.file-page-*`. The rail itself comes from the
 *  shared landing style, so Writer, Present and Sheets cannot drift apart. */
const OPEN_PAGE_STYLE_ID = 'suite-drive-open-style'
const OPEN_PAGE_STYLE = `
${RAIL_STYLE}
/* Left rail: the same 15.75rem column as the sibling backstages. */
.rb-backstage .rb-rail,
.file-page-inner {
  flex: 0 0 15.75rem;
  width: 15.75rem;
}
/* File dock: same inner padding and readable measure as Sheets. */
.rb-backstage .rb-pane,
.file-page-detail {
  box-sizing: border-box;
  padding: 1.5rem 2rem;
}
.rb-page {
  box-sizing: border-box;
  width: 100%;
  max-width: 48rem;
}
.rb-page-title {
  margin: 0 0 1.5rem;
  font-size: 1.75rem;
  font-weight: 600;
  line-height: 1.2;
}
.rb-section-title {
  margin: 1.25rem 0 0.5rem;
  font-size: 0.8125rem;
  font-weight: 600;
  color: #5f6364;
}
.rb-page-list {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}
/* One full-width enclosed row per file, with a 52px floor so the device row
   and the recent rows have the same height as Sheets'. */
.rb-page-item.suite-drive-row {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  box-sizing: border-box;
  width: 100%;
  min-height: 3.25rem;
  padding: 0.625rem 1rem;
  border: 1px solid #d6dedb;
  border-radius: 0.375rem;
  background: #ffffff;
  color: #1f1f1f;
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.rb-page-item.suite-drive-row:hover {
  background: #f2f6fa;
  border-color: var(--suite-open-blue);
}
.rb-page-item.suite-drive-row .rb-ico {
  flex: none;
  width: 1.25rem;
  height: 1.25rem;
  color: var(--suite-open-blue);
}
.rb-page-item.suite-drive-row .rb-item-text {
  display: flex;
  flex-direction: column;
  gap: 0.125rem;
  min-width: 0;
}
.rb-page-item.suite-drive-row .rb-item-label {
  overflow: hidden;
  color: #1f1f1f;
  font-size: 0.875rem;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.rb-page-item.suite-drive-row .rb-item-desc {
  color: #5f6364;
  font-size: 0.75rem;
}
`
function ensureOpenPageStyle(doc: Document): void {
  if (doc.getElementById(OPEN_PAGE_STYLE_ID)) return
  const style = doc.createElement('style')
  style.id = OPEN_PAGE_STYLE_ID
  style.textContent = OPEN_PAGE_STYLE
  ;(doc.head || doc.documentElement).appendChild(style)
}

/**
 * Draw Drive's Word documents into the engine's Open surface using Present's
 * DOM shape (`.rb-pane` → `.rb-page` → `#suite-drive-open`). OpenDoc's own File
 * page exposes `#filePageDetail` instead; that is the fallback. Both keep the
 * same id and the same button wiring, so New/open actions come back to this
 * page's router pushes.
 */
function injectDriveIntoOpenPane() {
  const doc = frameEl.value?.contentDocument
  if (!doc) return
  // Only the Open pane belongs to this host. Rewriting the detail area while
  // New/Info/Export is showing would erase the engine's own pane — which is
  // why New document appeared to do nothing.
  if (!drivePaneRequested) return
  try {
    ensureOpenPageStyle(doc)
    const pane = doc.querySelector('.rb-pane') as HTMLElement | null
    let page: HTMLElement | null = null
    if (pane) {
      page = pane.querySelector('section[data-page="open"], .rb-page-open') as HTMLElement | null
      if (!page) {
        page = Array.from(pane.querySelectorAll('section.rb-page')).find(
          (s) => (s.querySelector('.rb-page-title')?.textContent || '').trim() === 'Open',
        ) as HTMLElement | null
      }
      if (!page) {
        page = doc.createElement('section')
        page.className = 'rb-page'
        page.setAttribute('data-page', 'open')
        pane.appendChild(page)
      }
      // Present replaces the local browse UI with the Drive-backed list.
    } else {
      page = doc.getElementById('filePageDetail') as HTMLElement | null
      if (!page) return
    }

    renderPresentOpenPage(
      doc,
      page,
      (entry) => openDriveEntry(entry),
      () => deviceInput.value?.click(),
    )
  } catch {
    // best-effort DOM injection
  }
}

function onFrameLoad() {
  hideEngineAiSettings(frameEl.value)
  injectCollaboration()
  // The capture-phase rail binding is needed on a document route too: that is
  // where a visitor actually meets File ▸ Open / New. The Drive list itself is
  // only drawn on the landing or after an explicit Open click (see
  // `drivePaneRequested`), so the engine's own File panes are left alone.
  applyFilePage()
  if (isLanding.value) injectDriveIntoOpenPane()
  // The engine paints its backstage progressively; Present retries the same
  // way, and a MutationObserver keeps the list fresh when the File page
  // re-renders. Disconnect while injecting so our own DOM writes cannot
  // retrigger the observer.
  if (injectTimer !== null) window.clearInterval(injectTimer)
  let tries = 0
  injectTimer = window.setInterval(() => {
    tries += 1
    applyFilePage()
    if (isLanding.value) injectDriveIntoOpenPane()
    if (tries > 20) {
      window.clearInterval(injectTimer as number)
      injectTimer = null
    }
  }, 500)

  const doc = frameEl.value?.contentDocument
  if (!doc) return
  const target = doc.querySelector('.rb-pane') || doc.getElementById('filePageDetail') || doc.body
  if (!target) return
  if (observer) observer.disconnect()
  observer = new MutationObserver(() => {
    if (!observer) return
    observer.disconnect()
    injectDriveIntoOpenPane()
    observer.observe(target, { childList: true, subtree: true })
  })
  observer.observe(target, { childList: true, subtree: true })
}

const quickView = ref(
  shouldUseQuickView({
    hasId: Boolean(props.id) && !isLanding.value,
    width: window.innerWidth,
    coarsePointer: Boolean(window.matchMedia?.('(pointer: coarse)')?.matches),
    forceEdit: isEditForced(window.location.search),
  }),
)

function startEditing() {
  quickView.value = false
  void open()
}

onMounted(() => {
  mount()
  if (isLanding.value) {
    startAutoSync()
    void openLanding()
  } else if (quickView.value) {
    // Only the small text preview is fetched; the WASM engine loads on Edit.
  } else void open()
})

onBeforeUnmount(() => {
  if (injectTimer !== null) {
    window.clearInterval(injectTimer)
    injectTimer = null
  }
  if (observer) {
    observer.disconnect()
    observer = null
  }
  unmount()
})
</script>
