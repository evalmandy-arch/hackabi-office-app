<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-surface-white">
    <div class="relative flex-1 overflow-hidden">
      <iframe
        v-if="frameSrc"
        ref="frameEl"
        class="h-full w-full border-0 transition-opacity duration-200"
        :class="frameReady ? 'opacity-100' : 'opacity-0'"
        title="OpenPresent"
        :sandbox="sandbox"
        :src="frameSrc"
        allow="fullscreen"
        @load="onFrameLoad"
      />
      <EditorLoading :loading="loading" :label="displayedLoadingLabel" />
      <EditorAiHost id="" name="Present" editor="present" :can-write="true" />
      <input
        ref="deviceInput"
        type="file"
        class="hidden"
        :accept="deviceAccept"
        @change="onDeviceFile"
      />
      <div
        v-if="error"
        class="absolute inset-0 grid place-items-center bg-surface-white p-6 text-center"
      >
        <div class="max-w-md space-y-2">
          <div class="text-base font-medium text-ink-gray-9">Slides could not be started</div>
          <div class="text-sm text-ink-gray-6">{{ error }}</div>
          <Button variant="outline" @click="reload">Try again</Button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Button, call, toast } from 'frappe-ui'
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'

import { resolveEngineFrameSrc } from '@/utils/officeEngine'
import { useOfficeDeviceOpen, useOfficeDriveList } from '@/utils/officeDrive'
import EditorAiHost from '@/components/office/EditorAiHost.vue'
import EditorLoading from '@/components/office/EditorLoading.vue'

const router = useRouter()
const frameEl = ref<HTMLIFrameElement | null>(null)
const frameSrc = ref('')
const loading = ref(true)
const error = ref('')
const frameReady = ref(false)
const displayedLoadingLabel = computed(() =>
  frameReady.value ? 'Opening Present…' : 'Starting Present…',
)
const { files, refresh: loadFiles, startAutoSync } = useOfficeDriveList('present')
const deviceInput = ref<HTMLInputElement | null>(null)

// Save As / Download a Copy / PDF and PNG exports use an anchor download in
// the frame; without allow-downloads Chromium silently drops all of them.
const sandbox = 'allow-scripts allow-same-origin allow-modals allow-downloads'
const ENGINE_ROOT = '/assets/suite/unified/pptx'
const CHANNEL = 'suiteOffice'
let observer: MutationObserver | null = null
let injectTimer: number | null = null

function slugFor(name: string) {
  return String(name || '')
    .replace(/\.[^.]+$/, '')
    .replace(/[^a-zA-Z0-9._-]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60)
}

function openFile(file: any) {
  if (!file?.name) return
  router.push({ name: 'slides-open-present', params: { id: file.name, slug: slugFor(file.file_name) } })
}

async function createNew() {
  try {
    const result = await call('suite.drive.api.office.create', { kind: 'pptx' }) as any
    if (result?.name) {
      router.push({ name: 'slides-open-present', params: { id: result.name, slug: slugFor(result.file_name || '') } })
    } else if (result?.url) {
      window.location.assign(result.url)
    }
  } catch (cause) {
    toast.error(cause instanceof Error ? cause.message : 'Could not create the presentation.')
  }
}

const { accept: deviceAccept, openFromDevice } = useOfficeDeviceOpen('present', async (entry) => {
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

function showBackstage(doc: Document) {
  try {
    const fileBtn = [...doc.querySelectorAll('button')].find(b => (b.textContent || '').trim() === 'File') as HTMLButtonElement | undefined
    fileBtn?.click()
    // A landing has no document behind the page: going back would reveal an
    // empty deck that Drive never stored. Writer and Sheets hide the same
    // control on their landings.
    const back = doc.querySelector('.rb-back') as HTMLElement | null
    if (back) back.style.display = 'none'
    const openItem = [...doc.querySelectorAll('.rb-rail-item')].find(b => (b.textContent || '').trim() === 'Open') as HTMLButtonElement | undefined
    openItem?.click()
    // Every time Open is shown, catch files added to Drive since the last poll.
    void loadFiles()
  } catch {}
}

function openPageRow(
  doc: Document,
  iconId: string,
  label: string,
  desc: string,
  onClick: () => void,
): HTMLButtonElement {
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
  use.setAttribute('href', `#fi-${iconId}`)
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

function renderPresentOpenPage(
  doc: Document,
  page: HTMLElement,
  onOpen: (entry: any) => void,
  onBrowse: () => void,
  onDevice: () => void,
): void {
  page.replaceChildren()
  const title = doc.createElement('h1')
  title.className = 'rb-page-title'
  title.textContent = 'Open'

  const section = doc.createElement('div')
  section.id = 'suite-drive-open'
  section.className = 'rb-section'

  const actions = doc.createElement('div')
  actions.className = 'rb-page-list'
  actions.appendChild(
    openPageRow(doc, 'folder_open', 'Browse', 'Open a PowerPoint presentation (.pptx) from Drive. It stays in this browser.', onBrowse),
  )
  actions.appendChild(
    openPageRow(doc, 'folder_open', 'Open from this device', 'Add a presentation to Drive and open it.', onDevice),
  )
  section.appendChild(actions)

  const recent = doc.createElement('h2')
  recent.className = 'rb-section-title'
  recent.textContent = 'Recent'
  section.appendChild(recent)

  const list = doc.createElement('div')
  list.className = 'rb-page-list'
  for (const file of files.value) {
    list.appendChild(
      openPageRow(
        doc,
        'presentation',
        file.file_name || file.name || 'Untitled',
        'In Drive',
        () => onOpen(file),
      ),
    )
  }
  if (!files.value.length) {
    const empty = doc.createElement('p')
    empty.textContent = 'No presentations in Drive yet.'
    empty.style.margin = '12px 0 0'
    empty.style.color = 'var(--ink-gray-5, #666)'
    list.appendChild(empty)
  }
  section.appendChild(list)
  page.append(title, section)
}

function injectDriveIntoOpenPane() {
  const doc = frameEl.value?.contentDocument
  if (!doc) return
  try {
    const pane = doc.querySelector('.rb-pane') as HTMLElement | null
    if (!pane) return

    let page = pane.querySelector('section[data-page="open"], .rb-page-open') as HTMLElement | null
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
    renderPresentOpenPage(
      doc,
      page,
      (entry) => openFile(entry),
      () => { void loadFiles().then(() => injectDriveIntoOpenPane()) },
      () => deviceInput.value?.click(),
    )
  } catch {}
}

function injectDrive() {
  const doc = frameEl.value?.contentDocument
  if (!doc) return
  showBackstage(doc)
  injectDriveIntoOpenPane()
}

/** Same ready-driven loader as Writer: the engine decides when it is on screen. */
function onMessage(event: MessageEvent) {
  if (event.origin !== window.location.origin) return
  if (frameEl.value && event.source !== frameEl.value.contentWindow) return
  const data = (event.data || {}) as { suite?: string; type?: string; message?: string }
  if (data.suite !== CHANNEL) return
  if (data.type === 'ready') {
    frameReady.value = true
    loading.value = false
  } else if (data.type === 'error' && loading.value) {
    error.value = data.message || 'The editor could not start.'
    loading.value = false
  }
}

function onFrameLoad() {
  const doc = frameEl.value?.contentDocument
  if (!doc) return
  try {
    frameEl.value?.contentWindow?.postMessage({ suite: CHANNEL, type: 'hello' }, window.location.origin)
  } catch {
    // A warm frame will post `ready` again on the next load.
  }
  // Try a few times as engine UI initializes.
  injectDrive()
  if (injectTimer) window.clearInterval(injectTimer)
  let tries = 0
  injectTimer = window.setInterval(() => {
    tries += 1
    injectDrive()
    if (tries > 20) {
      if (injectTimer) window.clearInterval(injectTimer)
      injectTimer = null
    }
  }, 500)

  const pane = doc.querySelector('.rb-pane') || doc.body
  if (observer) observer.disconnect()
  observer = new MutationObserver(() => {
    if (!observer) return
    // The injection rebuilds this same pane; watch our own writes would
    // re-trigger the observer forever. Disconnect, inject, then re-arm.
    observer.disconnect()
    injectDriveIntoOpenPane()
    observer.observe(pane, { childList: true, subtree: true })
  })
  observer.observe(pane, { childList: true, subtree: true })
}

function reload() { window.location.reload() }

onMounted(async () => {
  window.addEventListener('message', onMessage)
  startAutoSync()
  try {
    await loadFiles()
    frameSrc.value = await resolveEngineFrameSrc(ENGINE_ROOT, 'editor.html', '?landing=1')
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Unable to start Present'
    loading.value = false
    return
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('message', onMessage)
  if (observer) { try { observer.disconnect() } catch {} observer = null }
  if (injectTimer) { window.clearInterval(injectTimer); injectTimer = null }
})
</script>
