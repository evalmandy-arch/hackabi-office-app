<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-surface-white">
    <div class="relative flex-1 overflow-hidden">
      <iframe
        v-if="frameSrc"
        ref="frameEl"
        class="h-full w-full border-0"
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
      <div
        v-if="loading"
        class="absolute inset-0 grid place-items-center bg-surface-white/80 text-sm text-ink-gray-6"
      >
        {{ displayedLoadingLabel }}
      </div>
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
    </div>
  </div>
</template>

<script setup lang="ts">
import { Button, call, toast } from 'frappe-ui'
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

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
const sandbox = 'allow-scripts allow-same-origin'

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

const displayedLoadingLabel = computed(() =>
  isLanding.value
    ? (frameReady.value ? 'Opening Writer…' : 'Starting Writer…')
    : loadingLabel.value,
)

const driveFiles = ref<DriveEntry[]>([])
/** The landing starts on the Drive-backed Open pane. Once the visitor picks
 *  another File row, that pane belongs to the engine until they pick Open again. */
let drivePaneRequested = true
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

async function loadDriveFiles(): Promise<void> {
  try {
    const result = await call('suite.drive.api.office.list_files', { kind: 'word', limit: 200 })
    driveFiles.value = Array.isArray(result) ? result as DriveEntry[] : []
  } catch {
    driveFiles.value = []
  }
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

/** Resolve a build-pinned URL without duplicating the engine's saver. */
async function resolveLandingSrc(): Promise<string> {
  try {
    const response = await fetch(`${ENGINE_ROOT}/current.json`, { cache: 'no-store' })
    if (response.ok) {
      const manifest = (await response.json()) as { build?: unknown }
      const build = typeof manifest.build === 'string' ? manifest.build : ''
      if (/^[0-9a-z]{6,64}$/i.test(build)) {
        return `${ENGINE_ROOT}/${build}/editor.html${frameQuery}`
      }
    }
  } catch {
    // A missing manifest falls through to the unversioned path.
  }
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

/** Present shows the File backstage and its Open pane; a landing has no document
 *  behind it, so the control that would take the visitor back to an empty editor
 *  is hidden. */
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
    if (openItem) {
      // Only claim the pane on the FIRST paint. Re-selecting Open on every
      // retry used to overwrite Info, Export, Print, Share and Options the
      // moment somebody clicked them.
      if (!openInitiallySelected) {
        openInitiallySelected = true
        openItem.setAttribute('aria-current', 'true')
      }
      if (!openItem.dataset.suiteOpenBound) {
        openItem.dataset.suiteOpenBound = '1'
        openItem.addEventListener(
          'click',
          (event) => {
            event.preventDefault()
            event.stopPropagation()
            drivePaneRequested = true
            for (const current of doc.querySelectorAll('[aria-current="true"]')) {
              current.setAttribute('aria-current', 'false')
            }
            openItem.setAttribute('aria-current', 'true')
            injectDriveIntoOpenPane()
          },
          true,
        )
      }
    }

    // Any other File row hands the pane back to the engine.
    for (const item of doc.querySelectorAll('.file-rail-item, .rb-rail-item')) {
      const el = item as HTMLElement
      if (el === openItem || el.dataset.suiteRailBound) continue
      el.dataset.suiteRailBound = '1'
      el.addEventListener('click', () => { drivePaneRequested = false }, true)
    }

    // Present's New page is a single Blank tile that creates in the host's
    // storage. OpenDoc's own New pane opens a local template in the engine,
    // which is not a Drive file — so the rail's New row creates here instead.
    const newItem = (doc.querySelector('[data-rail="new"]') ||
      Array.from(doc.querySelectorAll('.rb-rail-item, .file-rail-item')).find(
        (b) => (b.textContent || '').trim() === 'New document',
      )) as HTMLElement | undefined
    if (newItem && !newItem.dataset.suiteNewBound) {
      newItem.dataset.suiteNewBound = '1'
      newItem.addEventListener(
        'click',
        (event) => {
          event.preventDefault()
          event.stopPropagation()
          drivePaneRequested = false
          void createDriveDocument()
        },
        true,
      )
    }

    const back = (doc.querySelector('.rb-back') || doc.getElementById('filePageBack')) as HTMLElement | null
    if (back) back.style.display = 'none'
  } catch {
    // best effort: the engine's chrome may not be painted yet
  }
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
      page.replaceChildren()
      const title = doc.createElement('h1')
      title.className = 'rb-page-title'
      title.textContent = 'Open'
      page.appendChild(title)
    } else {
      page = doc.getElementById('filePageDetail') as HTMLElement | null
      if (!page) return
      if (!page.querySelector('#suite-drive-open')) {
        // The File page opens on Export by default. On a landing there is no
        // document to export, so the Drive list replaces that pane entirely.
        page.replaceChildren()
      }
    }

    let host = doc.getElementById('suite-drive-open') as HTMLElement | null
    if (!host) {
      const section = doc.createElement('div')
      section.className = 'rb-section'

      const head = doc.createElement('div')
      head.style.display = 'flex'
      head.style.alignItems = 'center'
      head.style.justifyContent = 'space-between'
      head.style.gap = '12px'
      head.style.marginBottom = '12px'
      const desc = doc.createElement('div')
      desc.textContent = 'Open a document from Drive.'
      desc.style.color = 'var(--ink-gray-6, #666)'
      const newBtn = doc.createElement('button')
      newBtn.type = 'button'
      newBtn.className = 'op-btn primary'
      newBtn.textContent = 'New document'
      newBtn.addEventListener('click', () => { void createDriveDocument() })
      head.append(desc, newBtn)

      host = doc.createElement('div')
      host.id = 'suite-drive-open'
      host.style.display = 'grid'
      host.style.gap = '8px'
      section.append(head, host)
      page.appendChild(section)
    }

    host.replaceChildren()
    if (!driveFiles.value.length) {
      const empty = doc.createElement('div')
      empty.textContent = 'No documents in Drive yet.'
      empty.style.padding = '12px 0'
      host.appendChild(empty)
      return
    }
    for (const file of driveFiles.value) {
      const btn = doc.createElement('button')
      btn.type = 'button'
      btn.className = 'rb-page-item suite-drive-row'
      const icon = doc.createElement('span')
      icon.className = 'rb-item-icon'
      icon.setAttribute('aria-hidden', 'true')
      icon.textContent = '▤'
      const text = doc.createElement('span')
      text.className = 'rb-item-text'
      const label = doc.createElement('span')
      label.className = 'rb-item-label'
      label.textContent = file.file_name || file.name || 'Untitled'
      const desc = doc.createElement('span')
      desc.className = 'rb-item-desc'
      desc.textContent = file.modified || 'In Drive'
      text.append(label, desc)
      btn.append(icon, text)
      btn.addEventListener('click', () => openDriveEntry(file))
      host.appendChild(btn)
    }
  } catch {
    // best-effort DOM injection
  }
}

function onFrameLoad() {
  injectCollaboration()
  if (!isLanding.value) return

  applyFilePage()
  injectDriveIntoOpenPane()
  // The engine paints its backstage progressively; Present retries the same
  // way, and a MutationObserver keeps the list fresh when the File page
  // re-renders. Disconnect while injecting so our own DOM writes cannot
  // retrigger the observer.
  if (injectTimer !== null) window.clearInterval(injectTimer)
  let tries = 0
  injectTimer = window.setInterval(() => {
    tries += 1
    applyFilePage()
    injectDriveIntoOpenPane()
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

onMounted(() => {
  mount()
  if (isLanding.value) void openLanding()
  else void open()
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
