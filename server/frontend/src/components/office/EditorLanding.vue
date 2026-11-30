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

function openPageRow(doc: Document, label: string, desc: string, onClick: () => void): HTMLButtonElement {
  const button = doc.createElement('button')
  button.type = 'button'
  button.className = 'rb-page-item suite-drive-row'
  const icon = doc.createElementNS('http://www.w3.org/2000/svg', 'svg')
  icon.setAttribute('viewBox', '0 0 20 20')
  icon.setAttribute('width', '20')
  icon.setAttribute('height', '20')
  icon.setAttribute('aria-hidden', 'true')
  icon.setAttribute('class', 'rb-ico')
  const use = doc.createElementNS('http://www.w3.org/2000/svg', 'use')
  use.setAttribute('href', `#fi-${props.fileIcon}`)
  icon.appendChild(use)
  const text = doc.createElement('span')
  text.className = 'rb-item-text'
  const name = doc.createElement('span')
  name.className = 'rb-item-label'
  name.textContent = label
  const detail = doc.createElement('span')
  detail.className = 'rb-item-desc'
  detail.textContent = desc
  text.append(name, detail)
  button.append(icon, text)
  button.addEventListener('click', onClick)
  return button
}

/** OpenDoc styles its File page with `file-page-*` classes, unlike Present
 *  and OpenCalc's `rb-page-*` classes. Mirror each engine's own markup so the
 *  Drive list looks native in all three. */
function renderOpenDocPage(doc: Document, page: HTMLElement): void {
  page.replaceChildren()
  const title = doc.createElement('h2')
  title.textContent = 'Open'
  const hint = doc.createElement('p')
  hint.className = 'file-detail-sub'
  hint.textContent = props.fileHint
  page.append(title, hint)

  const actions = doc.createElement('div')
  actions.className = 'file-page-item-group'
  const browse = doc.createElement('button')
  browse.type = 'button'
  browse.className = 'file-page-item'
  browse.append(Object.assign(doc.createElement('span'), { className: 'file-page-item-label', textContent: 'Browse' }))
  browse.addEventListener('click', () => { void loadFiles().then(injectDrive) })
  const device = doc.createElement('button')
  device.type = 'button'
  device.className = 'file-page-item'
  device.append(Object.assign(doc.createElement('span'), { className: 'file-page-item-label', textContent: 'Open from this device' }))
  device.addEventListener('click', () => deviceInput.value?.click())
  actions.append(browse, device)
  const rule = doc.createElement('hr')
  rule.className = 'file-page-rule'
  page.append(actions, rule)

  const heading = doc.createElement('p')
  heading.className = 'file-page-item-heading'
  heading.textContent = 'Recent'
  page.append(heading)
  const list = doc.createElement('div')
  list.className = 'file-page-item-group'
  for (const file of files.value) {
    const row = doc.createElement('button')
    row.type = 'button'
    row.className = 'file-page-item'
    row.append(Object.assign(doc.createElement('span'), { className: 'file-page-item-label', textContent: file.file_name || file.name || 'Untitled' }))
    row.append(Object.assign(doc.createElement('span'), { className: 'file-page-item-hint', textContent: 'In Drive' }))
    row.addEventListener('click', () => openFile(file))
    list.appendChild(row)
  }
  if (!files.value.length) {
    const empty = doc.createElement('p')
    empty.className = 'file-detail-sub'
    empty.textContent = `No ${props.noun}s in Drive yet.`
    list.appendChild(empty)
  }
  page.append(list)
}

function renderOpenPage(doc: Document, page: HTMLElement): void {
  if (page.id === 'filePageDetail') {
    renderOpenDocPage(doc, page)
    return
  }
  page.replaceChildren()
  const title = doc.createElement('h1')
  title.className = 'rb-page-title'
  title.textContent = 'Open'
  const section = doc.createElement('div')
  section.id = 'suite-drive-open'
  section.className = 'rb-section'
  const actions = doc.createElement('div')
  actions.className = 'rb-page-list'
  actions.appendChild(openPageRow(doc, 'Browse', props.fileHint, () => { void loadFiles().then(injectDrive) }))
  actions.appendChild(openPageRow(doc, 'Open from this device', `Add a ${props.noun} to Drive and open it.`, () => deviceInput.value?.click()))
  section.appendChild(actions)
  const recent = doc.createElement('h2')
  recent.className = 'rb-section-title'
  recent.textContent = 'Recent'
  section.appendChild(recent)
  const list = doc.createElement('div')
  list.className = 'rb-page-list'
  for (const file of files.value) {
    list.appendChild(openPageRow(doc, file.file_name || file.name || 'Untitled', 'In Drive', () => openFile(file)))
  }
  if (!files.value.length) {
    const empty = doc.createElement('p')
    empty.textContent = `No ${props.noun}s in Drive yet.`
    empty.style.margin = '12px 0 0'
    empty.style.color = 'var(--ink-gray-5, #666)'
    list.appendChild(empty)
  }
  section.appendChild(list)
  page.append(title, section)
}

/**
 * Same Open page in every engine. Bounded retries cover the engine repainting
 * its pane while we draw ours; no MutationObserver, so neither side loops.
 */
function injectDrive(): void {
  // OpenCalc owns its File page (now with the device row patched into it);
  // drawing over it used to lose the row on the next engine repaint.
  if (props.editor === 'sheets') return
  const doc = frameEl.value?.contentDocument
  if (!doc) return
  try {
    const pane = doc.querySelector('.rb-pane') as HTMLElement | null
    let page: HTMLElement | null = null
    if (pane) {
      page = pane.querySelector('section[data-page="open"], .rb-page-open, #suite-drive-open') as HTMLElement | null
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
      page.removeAttribute('hidden')
      const fileBtn = [...doc.querySelectorAll('button')].find((b) => (b.textContent || '').trim() === 'File') as HTMLButtonElement | undefined
      fileBtn?.click()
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
  if (!frameEl.value?.contentDocument) return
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
