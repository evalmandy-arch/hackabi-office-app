<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-surface-white">
    <div class="relative flex-1 overflow-hidden">
      <iframe
        v-if="frameSrc"
        ref="frameEl"
        class="h-full w-full border-0 transition-opacity duration-200"
        :class="frameReady ? 'opacity-100' : 'opacity-0'"
        title="OpenCalc"
        :sandbox="sandbox"
        :src="frameSrc"
        @load="onFrameLoad"
      />
      <EditorLoading :loading="loading" :label="displayedLoadingLabel" />
      <EditorAiHost id="" name="Sheets" editor="sheets" :can-write="true" />
      <!-- The Open page is drawn by Suite, not by the engine. OpenCalc's own
           File page stretches its rail across the viewport and reads like a
           native form; this keeps the same shell as Writer, Present and PDF. -->
      <div v-if="showOpen" class="absolute inset-0 z-20 flex flex-col bg-surface-white">
        <header class="shrink-0 border-b border-outline-gray-1 px-4 py-3 sm:px-6">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div class="min-w-0">
              <h1 class="truncate text-lg font-semibold text-ink-gray-9">Sheets</h1>
              <p class="truncate text-sm text-ink-gray-5">Open a spreadsheet from Drive, or create a new one.</p>
            </div>
            <div class="flex flex-wrap items-center gap-2">
              <Button variant="outline" :loading="listLoading" @click="loadFiles">Refresh</Button>
              <Button variant="outline" :loading="uploading" @click="deviceInput?.click()">Open from device</Button>
              <Button variant="solid" @click="createNew">New spreadsheet</Button>
            </div>
          </div>
        </header>
        <div class="min-h-0 flex-1 overflow-auto bg-surface-gray-1 p-4 sm:p-6">
          <div v-if="listLoading && !files.length" class="py-10 text-sm text-ink-gray-5">Loading spreadsheets…</div>
          <div v-else-if="!files.length" class="rounded-4 border border-outline-gray-1 bg-surface-white p-10 text-center text-sm text-ink-gray-6">
            No spreadsheets in Drive yet.
          </div>
          <ul v-else class="divide-y divide-outline-gray-1 overflow-hidden rounded-4 border border-outline-gray-1 bg-surface-white shadow-sm">
            <li v-for="file in files" :key="file.name">
              <button type="button" class="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-surface-gray-1" @click="openFile(file)">
                <span class="min-w-0 flex-1 truncate font-medium text-ink-gray-8">{{ file.file_name }}</span>
              </button>
            </li>
          </ul>
        </div>
      </div>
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
          <div class="text-base font-medium text-ink-gray-9">Sheets could not be started</div>
          <div class="text-sm text-ink-gray-6">{{ error }}</div>
          <Button variant="outline" @click="reload">Try again</Button>
        </div>
      </div>

    </div>
  </div>
</template>

<script setup lang="ts">
import { Button, call, toast } from 'frappe-ui'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { resolveEngineFrameSrc } from '@/utils/officeEngine'
import { useOfficeDeviceOpen, useOfficeDriveList } from '@/utils/officeDrive'
import EditorAiHost from '@/components/office/EditorAiHost.vue'
import EditorLoading from '@/components/office/EditorLoading.vue'

/**
 * Sheets entry. The WASM OpenCalc engine is mounted behind the Suite Open
 * page: `?landing=1` boots the engine while the Drive list is drawn here, the
 * same arrangement as Writer, Present and PDF. Drive stays the source of
 * truth; opening or creating a row routes to the engine's document page.
 */

const router = useRouter()
const frameEl = ref<HTMLIFrameElement | null>(null)
const frameSrc = ref('')
const loading = ref(true)
const error = ref('')
const frameReady = ref(false)
const displayedLoadingLabel = computed(() =>
  frameReady.value ? 'Opening Sheets…' : 'Starting Sheets…',
)
const { files, loading: listLoading, refresh: loadFiles, startAutoSync } = useOfficeDriveList('sheets')
const showOpen = ref(true)
const deviceInput = ref<HTMLInputElement | null>(null)
const creating = ref(false)

const sandbox = 'allow-scripts allow-same-origin'
const ENGINE_ROOT = '/assets/suite/unified/xlsx'
const CHANNEL = 'suiteOffice'

let wiredFrame: Window | null = null

function slugFor(name: string) {
  return String(name || '')
    .replace(/\.[^.]+$/, '')
    .replace(/[^a-zA-Z0-9._-]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60)
}

function openFile(file: any) {
  if (!file?.name) return
  showOpen.value = false
  router.push({ name: 'sheets-open-calc', params: { id: file.name, slug: slugFor(file.file_name) } })
}

async function createNew() {
  creating.value = true
  try {
    const result = await call('suite.drive.api.office.create', { kind: 'xlsx' }) as any
    if (result?.name) {
      router.push({ name: 'sheets-open-calc', params: { id: result.name, slug: slugFor(result.file_name || '') } })
    } else if (result?.url) {
      window.location.assign(result.url)
    }
  } catch (cause) {
    toast.error(cause instanceof Error ? cause.message : 'Could not create the spreadsheet.')
  } finally {
    creating.value = false
  }
}

const { accept: deviceAccept, uploading, openFromDevice } = useOfficeDeviceOpen('sheets', async (entry) => {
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

/** The frame is on screen behind the Suite Open page. */
function onEngineReady() {
  frameReady.value = true
  loading.value = false
}

function onMessage(event: MessageEvent) {
  if (event.origin !== window.location.origin) return
  if (frameEl.value && event.source !== frameEl.value.contentWindow) return
  const data = (event.data || {}) as { suite?: string; type?: string; message?: string }
  if (data.suite !== CHANNEL) return
  if (data.type === 'ready') {
    onEngineReady()
  } else if (data.type === 'error' && loading.value) {
    // A boot failure: the engine never became usable, so the entry must say so
    // rather than sit on "Starting Sheets…".
    error.value = data.message || 'The editor could not start.'
    loading.value = false
  }
}

function onFrameLoad() {
  const win = frameEl.value?.contentWindow
  if (!win || win.location.href === 'about:blank') return
  if (wiredFrame === win) return
  wiredFrame = win
  // The engine's File page asks the host to route; this page owns the router.
  win.addEventListener('suite-drive-open', (event: Event) => {
    const detail = (event as CustomEvent).detail
    if (detail) openFile(detail)
  })
  win.addEventListener('suite-drive-create', () => { void createNew() })
  // A warm engine can post `ready` before this hook runs.
  postToFrame({ type: 'hello' })
}

function reload() { window.location.reload() }

onMounted(async () => {
  window.addEventListener('message', onMessage)
  startAutoSync()
  try {
    await loadFiles()
    frameSrc.value = await resolveEngineFrameSrc(ENGINE_ROOT, 'editor.html', '?landing=1')
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Unable to start Sheets'
    loading.value = false
    return
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('message', onMessage)
  wiredFrame = null
})
</script>
