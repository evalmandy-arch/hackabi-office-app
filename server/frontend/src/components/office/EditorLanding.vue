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
      <!-- Same control on every editor: a device file becomes a Drive file,
           then opens in this engine. Drive stays the single file store. -->
      <button
        type="button"
        class="absolute bottom-4 left-4 z-20 rounded-md bg-surface-base px-3 py-2 text-xs shadow-md"
        :disabled="uploading"
        @click="deviceInput?.click()"
      >
        {{ uploading ? 'Adding…' : 'Open from device' }}
      </button>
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
 * directly; this page only supplies the shared chrome, the loading sequence,
 * the device-file entry and a Drive-backed File ▸ Open page. Writer and
 * Present expose that page as DOM in their own frame, OpenCalc accepts a
 * `driveFiles` bridge message; the UX is identical either way.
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
const {
  files,
  refresh: loadFiles,
  startAutoSync,
} = useOfficeDriveList(props.editor)
const deviceInput = ref<HTMLInputElement | null>(null)
const CHANNEL = 'suiteOffice'

let wiredFrame: Window | null = null
let injectTimer: number | null = null
let observer: MutationObserver | null = null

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

function postToFrame(message: Record<string, unknown>) {
  try {
    frameEl.value?.contentWindow?.postMessage({ suite: CHANNEL, ...message }, window.location.origin)
  } catch {
    // The frame left; the next `ready` asks again.
  }
}

/** Writer and Present draw their Open pane in the frame; OpenCalc draws its own. */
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

function renderOpenPage(doc: Document, page: HTMLElement): void {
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

function injectDrive() {
  if (props.editor === 'sheets') return
  const doc = frameEl.value?.contentDocument
  if (!doc) return
  try {
    const pane = doc.querySelector('.rb-pane') as HTMLElement | null
    let page: HTMLElement | null = null
    if (pane) {
      page = pane.querySelector('section[data-page="open"], .rb-page-open') as HTMLElement | null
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
      const openItem = [...doc.querySelectorAll('.rb-rail-item')].find((b) => (b.textContent || '').trim() === 'Open') as HTMLButtonElement | undefined
      openItem?.click()
    } else {
      page = doc.getElementById('filePageDetail') as HTMLElement | null
      if (!page) return
    }
    renderOpenPage(doc, page)
  } catch {
    // best-effort injection while the engine paints
  }
}

function onEngineReady() {
  frameReady.value = true
  loading.value = false
  if (props.editor === 'sheets') postToFrame({ type: 'driveFiles', files: files.value })
  else injectDrive()
}

// New Drive files reach both the host-drawn page and OpenCalc's own page.
watch(files, (rows) => {
  if (!frameReady.value) return
  if (props.editor === 'sheets') postToFrame({ type: 'driveFiles', files: rows })
  else injectDrive()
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

function onFrameLoad() {
  const doc = frameEl.value?.contentDocument
  const win = frameEl.value?.contentWindow
  if (!doc || !win || win.location.href === 'about:blank') return
  postToFrame({ type: 'hello' })

  if (props.editor === 'sheets') {
    if (wiredFrame === win) return
    wiredFrame = win
    win.addEventListener('suite-drive-open', (event: Event) => {
      const detail = (event as CustomEvent).detail
      if (detail) openFile(detail)
    })
    win.addEventListener('suite-drive-create', () => { void createNew() })
    return
  }

  injectDrive()
  if (injectTimer !== null) window.clearInterval(injectTimer)
  let tries = 0
  injectTimer = window.setInterval(() => {
    tries += 1
    injectDrive()
    if (tries > 20) {
      if (injectTimer !== null) window.clearInterval(injectTimer)
      injectTimer = null
    }
  }, 500)
  const target = doc.querySelector('.rb-pane') || doc.body
  if (observer) observer.disconnect()
  observer = new MutationObserver(() => {
    if (!observer) return
    observer.disconnect()
    injectDrive()
    observer.observe(target, { childList: true, subtree: true })
  })
  observer.observe(target, { childList: true, subtree: true })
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
  if (observer) observer.disconnect()
  observer = null
  wiredFrame = null
})
</script>
