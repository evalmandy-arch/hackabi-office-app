<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-surface-white">
    <div class="relative flex-1 overflow-hidden">
      <iframe
        v-if="frameSrc"
        ref="frameEl"
        class="h-full w-full border-0 transition-opacity duration-200"
        :class="frameReady ? 'opacity-100' : 'opacity-0'"
        :title="name"
        :sandbox="sandbox"
        :src="frameSrc"
        @load="onFrameLoad"
      />
      <EditorLoading :loading="loading" :label="displayedLoadingLabel" />
      <EditorAiHost :id="''" :name="name" :editor="editor" :can-write="false" />
      <!-- No overlay control: "Open from this device" is a row in the same
           File ▸ Open page the engines use for Drive files. -->
      <input ref="deviceInput" type="file" class="hidden" :accept="accept" @change="onDeviceFile" />
      <div
        v-if="error"
        class="absolute inset-0 z-30 grid place-items-center bg-surface-white p-6 text-center"
      >
        <div class="max-w-md space-y-2">
          <div class="text-base font-medium text-ink-gray-9">{{ name }} could not be started</div>
          <div class="text-sm text-ink-gray-6">{{ error }}</div>
          <Button variant="outline" @click="reload">Try again</Button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Button, call, toast } from 'frappe-ui'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { resolveEngineFrameSrc } from '@/utils/officeEngine'
import { useOfficeDeviceOpen, useOfficeDriveList } from '@/utils/officeDrive'
import EditorAiHost from './EditorAiHost.vue'
import EditorLoading from './EditorLoading.vue'
import { OPEN_BLUE, RAIL_STYLE, RAIL_STYLE_ID } from './openPageStyle'

type Editor = 'writer' | 'present' | 'sheets'

/**
 * The single landing for every WASM editor. Each app tile opens its engine
 * directly; this page supplies the shared loading sequence, the AI dock and
 * a Drive-backed File ▸ Open page drawn into the engine's own Open pane.
 */
const props = withDefaults(defineProps<{
  editor: Editor
  name: string
  engineRoot: string
  frameQuery: string
  documentRoute: string
  createKind: 'docx' | 'pptx' | 'xlsx'
  noun: string
  fileHint: string
  fileIcon: string
  sandbox: string
}>(), { frameQuery: '' })

const router = useRouter()
const frameEl = ref<HTMLIFrameElement | null>(null)
const frameSrc = ref('')
const loading = ref(true)
const error = ref('')
const frameReady = ref(false)
const displayedLoadingLabel = computed(() =>
  frameReady.value ? `Opening ${props.name}…` : `Starting ${props.name}…`,
)
const { files, refresh: loadFiles, startAutoSync } = useOfficeDriveList(props.editor)
const deviceInput = ref<HTMLInputElement | null>(null)
const CHANNEL = 'suiteOffice'

let injectTimer: number | null = null

function slugFor(name: string) {
  return String(name || '')
    .replace(/\.[^.]+$/, '')
    .replace(/[^a-zA-Z0-9._-]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60)
}

function openFile(file: { name?: string; file_name?: string }) {
  if (!file?.name) return
  router.push({
    name: props.documentRoute,
    params: { id: file.name, slug: slugFor(file.file_name || '') },
  })
}

async function createNew() {
  try {
    const result = await call('suite.drive.api.office.create', { kind: props.createKind }) as any
    if (result?.name) openFile(result)
    else if (result?.url) window.location.assign(result.url)
  } catch (cause) {
    toast.error(cause instanceof Error ? cause.message : `Could not create the ${props.noun}.`)
  }
}

const { accept, uploading, openFromDevice } = useOfficeDeviceOpen(props.editor, async (entry) => {
  await loadFiles()
  toast.success(`${entry.file_name} added to Drive`)
  openFile(entry)
})

function onDeviceFile(event: Event) {
  const input = event.target as HTMLInputElement
  const picked = input.files?.[0]
  input.value = ''
  void openFromDevice(picked).catch((cause) => {
    toast.error(cause instanceof Error ? cause.message : 'Could not open that file.')
  })
}

/** Drive's byte count in the engine's own size vocabulary (see OpenCalc's
 *  `sizeText`), so a row reads like the rest of the File backstage. */
function formatSize(bytes?: number): string {
  const size = Number(bytes) || 0
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${Math.round(size / 1024)} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}

/** One row, one enclosed box: the engine's `.rb-page-item.suite-drive-row`
 *  supplies the border and radius in Present, but OpenDoc's own sheet
 *  overrides that rule inside `#filePageDetail`. Restore just those two
 *  properties (and the blue icon) there rather than adding a second rail. */
const DRIVE_STYLE_ID = 'suite-drive-open-style'
const DRIVE_STYLE = `
.rb-page-item.suite-drive-row .rb-ico {
  color: var(--suite-open-blue) !important;
  width: 1.25rem;
  height: 1.25rem;
}
#filePageDetail .rb-page-item.suite-drive-row {
  padding: 0.625rem 1rem;
  border: 1px solid var(--line-strong, #d6dedb);
  border-radius: 0.375rem;
  background: var(--surface, #ffffff);
}
/* Mirror Sheets' content measure instead of stretching rows edge to edge. */
#filePageDetail .rb-page-list,
#suite-drive-open .rb-page-list {
  max-width: 56rem;
}
`
/** The rail is shared by all three engines, so it is injected even on Sheets'
 *  own File page (where this host draws no Drive rows). */
/** Sheets kept its green rail; the shared blue is for Writer/Present.
 *  Light green pane with a dark green highlight (the inverse of the
 *  blue treatment), and white text on the highlighted row. */
const SHEETS_GREEN_RAIL = `
:root {
  --suite-open-blue: #0b6b3a;
  --suite-open-blue-strong: #08552d;
}
.rb-rail {
  background: #e3eae6 !important;
}
.rb-rail .rb-rail-item {
  color: #1b1e24 !important;
}
.rb-rail .rb-rail-item:hover {
  background: rgba(11, 107, 58, 0.12) !important;
  color: #1b1e24 !important;
}
.rb-rail .rb-rail-item.is-on,
.rb-rail .rb-rail-item[aria-current="page"] {
  background: #0b6b3a !important;
  color: #ffffff !important;
}
`

function ensureRailStyle(doc: Document, editor?: string): void {
  if (doc.getElementById(RAIL_STYLE_ID)) return
  const style = doc.createElement('style')
  style.id = RAIL_STYLE_ID
  style.textContent = editor === 'sheets' ? RAIL_STYLE + SHEETS_GREEN_RAIL : RAIL_STYLE
  ;(doc.head || doc.documentElement).appendChild(style)
}

function ensureDriveStyle(doc: Document, editor?: string): void {
  ensureRailStyle(doc, editor)
  if (doc.getElementById(DRIVE_STYLE_ID)) return
  const style = doc.createElement('style')
  style.id = DRIVE_STYLE_ID
  style.textContent = DRIVE_STYLE
  ;(doc.head || doc.documentElement).appendChild(style)
}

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
  const mark = doc.createElementNS('http://www.w3.org/2000/svg', 'svg')
  mark.setAttribute('viewBox', '0 0 20 20')
  mark.setAttribute('width', '20')
  mark.setAttribute('height', '20')
  mark.setAttribute('aria-hidden', 'true')
  mark.setAttribute('class', 'rb-ico')
  // Present's engine page has a CSP that blocks injected <style> tags, so the
  // reference blue has to be set on the element itself.
  mark.style.color = OPEN_BLUE
  if (icon === 'folder') {
    // The sprite has no plain closed-folder symbol, and the device row must
    // show a folder, not `folder_open`.
    const path = doc.createElementNS('http://www.w3.org/2000/svg', 'path')
    path.setAttribute(
      'd',
      'M2.5 5.5A1.5 1.5 0 0 1 4 4h3.09c.4 0 .78.16 1.06.44L9.7 6h6.8A1.5 1.5 0 0 1 18 7.5v7a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 2 14.5z',
    )
    path.setAttribute('fill', 'currentColor')
    mark.appendChild(path)
  } else {
    const use = doc.createElementNS('http://www.w3.org/2000/svg', 'use')
    use.setAttribute('href', `#fi-${icon}`)
    mark.appendChild(use)
  }
  const text = doc.createElement('span')
  text.className = 'rb-item-text'
  const name = doc.createElement('span')
  name.className = 'rb-item-label'
  name.textContent = label
  const detail = doc.createElement('span')
  detail.className = 'rb-item-desc'
  detail.textContent = desc
  text.append(name, detail)
  button.append(mark, text)
  button.addEventListener('click', onClick)
  return button
}

/** The engine marks its rail's New tab current when it paints. Our Open
 *  surface replaces that pane, so keep the rail in sync with what is shown.
 *  Writer tags its rail buttons with `data-rail`; Present marks the active
 *  one with `aria-current="page"` and a class, so handle both shapes. */
function markOpenRail(doc: Document): void {
  for (const item of doc.querySelectorAll('[data-rail]')) {
    item.setAttribute('aria-current', item.getAttribute('data-rail') === 'file.open' ? 'true' : 'false')
  }
  for (const item of doc.querySelectorAll('.rb-rail-item')) {
    const label = (item.textContent || '').trim()
    const on = label === 'Open'
    item.classList.toggle('is-on', on)
    item.setAttribute('aria-current', on ? 'page' : 'false')
  }
}

/** The rail button that opens the Open page, in either engine's markup. */
function openRailButton(doc: Document): HTMLElement | null {
  const tagged = doc.querySelector('[data-rail="file.open"]') as HTMLElement | null
  if (tagged) return tagged
  return [...doc.querySelectorAll('.rb-rail-item')].find(
    (item) => (item.textContent || '').trim() === 'Open',
  ) as HTMLElement | null
}

/** The same File ▸ Open surface in Writer and Present: one device row, then
 *  one enclosed row per Drive file with its size. OpenCalc keeps its own
 *  engine-drawn page (see `injectDrive`), so this is never used for Sheets. */
function renderOpenPage(doc: Document, page: HTMLElement): void {
  ensureDriveStyle(doc, props.editor)
  markOpenRail(doc)
  page.replaceChildren()
  const title = doc.createElement('h1')
  title.className = 'rb-page-title'
  title.textContent = 'Open'
  const section = doc.createElement('div')
  section.id = 'suite-drive-open'
  section.className = 'rb-section'

  // The reference layout has exactly one box above "Recent": the device row.
  // No Browse and no New row -- both are Engine chrome or router pushes.
  const actions = doc.createElement('div')
  actions.className = 'rb-page-list'
  actions.appendChild(openPageRow(
    doc,
    'folder',
    'Open from this device',
    `Add a ${props.noun} to Drive and open it.`,
    () => deviceInput.value?.click(),
  ))
  section.appendChild(actions)

  const recent = doc.createElement('h2')
  recent.className = 'rb-section-title'
  recent.textContent = 'Recent'
  section.appendChild(recent)

  const list = doc.createElement('div')
  list.className = 'rb-page-list'
  for (const file of files.value) {
    list.appendChild(openPageRow(
      doc,
      props.fileIcon,
      file.file_name || file.name || 'Untitled',
      formatSize(file.file_size),
      () => openFile(file),
    ))
  }
  if (!files.value.length) {
    const empty = doc.createElement('p')
    empty.className = 'rb-item-desc'
    empty.textContent = `No ${props.noun}s in Drive yet.`
    empty.style.margin = '12px 0 0'
    list.appendChild(empty)
  }
  section.appendChild(list)
  page.append(title, section)
}

/**
 * Draw the host-owned Open page into Writer/Present's own pane. Bounded
 * retries cover the engine repainting its pane; no MutationObserver, so
 * neither side loops. Re-running replaces our rows rather than adding to
 * them, and the File tab is only clicked while the pane is actually closed.
 */
function injectDrive(): void {
  // OpenCalc owns its File page (device row added by
  // `0004-suite-device-open.patch`). Never draw a second page, rail or
  // overlay there: its MutationObserver already redraws on every repaint.
  if (props.editor === 'sheets') return
  const doc = frameEl.value?.contentDocument
  if (!doc) return
  try {
    const pane = doc.querySelector('.rb-pane') as HTMLElement | null
    let page: HTMLElement | null = null
    if (pane) {
      // Only page *containers*: `#suite-drive-open` is a section inside the
      // page, and treating it as the page nested a new page on every retry.
      page = pane.querySelector('section[data-page="open"], section.rb-page-open') as HTMLElement | null
      if (!page) {
        page = [...pane.querySelectorAll('section.rb-page')].find(
          (s) => (s.querySelector('.rb-page-title')?.textContent || '').trim() === 'Open',
        ) as HTMLElement | null
      }
      if (!page) {
        page = doc.createElement('section')
        page.className = 'rb-page'
        page.setAttribute('data-page', 'open')
        pane.appendChild(page)
      }
      // Land on File ▸ Open, not the engine's New page. The rail only exists
      // once the backstage is open, so open File first when it is missing.
      // Let the next bounded retry draw into the page the engine rebuilds.
      const openRail = openRailButton(doc)
      const current = openRail?.getAttribute('aria-current')
      if (!openRail || (current !== 'true' && current !== 'page')) {
        const target = openRail || [...doc.querySelectorAll('button')].find(
          (b) => (b.textContent || '').trim() === 'File',
        ) as HTMLButtonElement | undefined
        target?.click()
        return
      }
      page.removeAttribute('hidden')
      const back = doc.querySelector('.rb-back') as HTMLElement | null
      if (back) back.style.display = 'none'
    } else {
      page = doc.getElementById('filePageDetail') as HTMLElement | null
      if (!page) return
    }
    renderOpenPage(doc, page)
  } catch {
    // best effort while the engine paints
  }
}

function postToFrame(message: Record<string, unknown>) {
  try {
    frameEl.value?.contentWindow?.postMessage({ suite: CHANNEL, ...message }, window.location.origin)
  } catch {
    // A warm engine posts `ready` on the next load.
  }
}

function postHello() {
  postToFrame({ type: 'hello' })
}

function sendDriveList(rows = files.value) {
  if (props.editor !== 'sheets') return
  // `files` is a Vue reactive Proxy; postMessage cannot structured-clone a
  // Proxy, so send plain objects or the engine silently receives nothing.
  postToFrame({ type: 'driveFiles', files: rows.map((row) => ({ ...row })) })
}

function onEngineReady() {
  frameReady.value = true
  loading.value = false
  // OpenCalc draws its own File page from this message; without it the page
  // shows "No spreadsheets in Drive yet" even when Drive has files.
  sendDriveList()
  injectDrive()
}

// Polls keep Drive fresh in both kinds of engine.
watch(files, (rows) => {
  if (!frameReady.value) return
  sendDriveList(rows)
  injectDrive()
})

function onMessage(event: MessageEvent) {
  if (event.origin !== window.location.origin) return
  if (frameEl.value && event.source !== frameEl.value.contentWindow) return
  const data = (event.data || {}) as { suite?: string; type?: string; message?: string }
  if (data.suite !== CHANNEL) return
  if (data.type === 'ready') onEngineReady()
  else if (data.type === 'error' && loading.value) {
    error.value = data.message || 'The editor could not start.'
    loading.value = false
  }
}

let wiredFrame: Window | null = null

function onFrameLoad() {
  const doc = frameEl.value?.contentDocument
  if (!doc) return
  // Same rail treatment in Writer, Present and Sheets, including Sheets'
  // engine-drawn File page (which keeps its green accent).
  ensureRailStyle(doc, props.editor)
  const win = frameEl.value.contentWindow
  if (props.editor === 'sheets' && win && wiredFrame !== win) {
    wiredFrame = win
    // OpenCalc's own File page owns its rows; these events are its only way
    // back to the host router and the shared device picker.
    win.addEventListener('suite-drive-open', (event: Event) => {
      const detail = (event as CustomEvent).detail
      if (detail) openFile(detail)
    })
    win.addEventListener('suite-drive-create', () => { void createNew() })
    win.addEventListener('suite-drive-device', () => deviceInput.value?.click())
  }
  postHello()
  injectDrive()
  if (injectTimer !== null) window.clearInterval(injectTimer)
  let tries = 0
  injectTimer = window.setInterval(() => {
    tries += 1
    injectDrive()
    if (tries >= 12) {
      if (injectTimer !== null) window.clearInterval(injectTimer)
      injectTimer = null
    }
  }, 250)
}

function reload() { window.location.reload() }

onMounted(async () => {
  window.addEventListener('message', onMessage)
  startAutoSync()
  try {
    await loadFiles()
    frameSrc.value = await resolveEngineFrameSrc(props.engineRoot, 'editor.html', props.frameQuery)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : `Unable to start ${props.name}`
    loading.value = false
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('message', onMessage)
  if (injectTimer !== null) window.clearInterval(injectTimer)
  injectTimer = null
  wiredFrame = null
})
</script>
