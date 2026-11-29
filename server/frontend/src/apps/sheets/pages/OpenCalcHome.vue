<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-surface-white">
    <div class="relative flex-1 overflow-hidden">
      <iframe
        v-if="frameSrc"
        ref="frameEl"
        class="h-full w-full border-0"
        title="OpenCalc"
        :sandbox="sandbox"
        :src="frameSrc"
        @load="onFrameLoad"
      />
      <EditorLoading :loading="loading" :label="loadingLabel" />
      <EditorAiHost id="" name="Sheets" editor="sheets" :can-write="true" />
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

      <!-- Fallback only. The landing surface is the engine's own File page (as
           Writer and Present land); this host-drawn list appears if a build
           fails to open that page, so the app entry is never a blank workbook. -->
      <div v-if="fallback" class="absolute inset-0 z-10 flex flex-col bg-surface-white">
        <header class="shrink-0 border-b border-outline-gray-1 bg-surface-base">
          <div class="mx-auto flex w-full max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
            <div class="min-w-0">
              <h1 class="truncate text-lg font-semibold text-ink-gray-9">Sheets</h1>
              <p class="truncate text-sm text-ink-gray-5">Open a spreadsheet from Drive, or create a new one.</p>
            </div>
            <Button variant="solid" :loading="creating" @click="createNew">New spreadsheet</Button>
          </div>
        </header>
        <div class="min-h-0 flex-1 overflow-auto bg-surface-gray-1">
          <div class="mx-auto w-full max-w-5xl px-4 py-4 sm:px-6 sm:py-6">
            <div v-if="filesLoading" class="py-10 text-sm text-ink-gray-5">Loading spreadsheets…</div>
            <div v-else-if="!files.length" class="rounded-4 border border-outline-gray-1 bg-surface-base p-10 text-center text-sm text-ink-gray-6 shadow-sm">
              No spreadsheets in Drive yet.
            </div>
            <ul v-else class="divide-y divide-outline-gray-1 overflow-hidden rounded-4 border border-outline-gray-1 bg-surface-base shadow-sm">
              <li v-for="file in files" :key="file.name">
                <button
                  type="button"
                  class="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-surface-gray-2 active:bg-surface-gray-3"
                  @click="openFile(file)"
                >
                  <span class="min-w-0 flex-1">
                    <span class="block truncate font-medium text-ink-gray-8">{{ file.file_name }}</span>
                    <span class="block text-sm text-ink-gray-5">{{ sizeText(file.file_size) }}</span>
                  </span>
                </button>
              </li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Button, call, toast } from 'frappe-ui'
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { getMethodCached } from '@/utils/get'
import EditorAiHost from '@/components/office/EditorAiHost.vue'
import EditorLoading from '@/components/office/EditorLoading.vue'

/**
 * Sheets entry. The landing surface is the engine's own File page, backed by
 * Drive — the same arrangement Writer and Present use. The engine's host bridge
 * (`hosts/opencalc/editor-host.js`) opens that page and draws the workbook list
 * from the `driveFiles` message this page sends; every open/create comes back
 * as an event, and this page owns the route because it owns the URL.
 *
 * Drive stays the single source of truth: the list is
 * `suite.drive.api.office.list_files`, and new workbooks come from
 * `suite.drive.api.office.create`.
 */

const router = useRouter()
const frameEl = ref<HTMLIFrameElement | null>(null)
const frameSrc = ref('')
const loading = ref(true)
const error = ref('')
const loadingLabel = ref('Starting Sheets…')
const files = ref<any[]>([])
const filesLoading = ref(false)
const creating = ref(false)
/** Only when the engine's own File page never appears. */
const fallback = ref(false)

const sandbox = 'allow-scripts allow-same-origin'
const ENGINE_ROOT = '/assets/suite/unified/xlsx'
const CHANNEL = 'suiteOffice'

let wiredFrame: Window | null = null
let fallbackTimer: number | null = null

function slugFor(name: string) {
  return String(name || '')
    .replace(/\.[^.]+$/, '')
    .replace(/[^a-zA-Z0-9._-]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60)
}

function sizeText(bytes: number) {
  const size = Number(bytes) || 0
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${Math.round(size / 1024)} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}

async function resolveFrameSrc() {
  try {
    const response = await fetch(`${ENGINE_ROOT}/current.json`, { cache: 'no-store' })
    if (response.ok) {
      const manifest = await response.json() as { build?: string }
      const build = typeof manifest.build === 'string' ? manifest.build : ''
      if (/^[0-9a-z]{6,64}$/i.test(build)) return `${ENGINE_ROOT}/${build}/editor.html?landing=1`
    }
  } catch {}
  return `${ENGINE_ROOT}/editor.html?landing=1`
}

async function loadFiles() {
  filesLoading.value = true
  try {
    const result = await getMethodCached<unknown[]>('suite.drive.api.office.list_files', { kind: 'cell', limit: 200 })
    files.value = Array.isArray(result) ? result : []
  } catch {
    files.value = []
  } finally {
    filesLoading.value = false
  }
}

function openFile(file: any) {
  if (!file?.name) return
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

function postToFrame(message: Record<string, unknown>) {
  try {
    frameEl.value?.contentWindow?.postMessage({ suite: CHANNEL, ...message }, window.location.origin)
  } catch {
    // The frame left; the next `ready` asks again.
  }
}

/** The engine is up: hand it Drive's list and open its File page. */
function onEngineReady() {
  loading.value = false
  postToFrame({ type: 'driveFiles', files: files.value })
  postToFrame({ type: 'showFilePage' })
  watchForFilePage()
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

/** If the engine's own File page does not appear, show the host list instead. */
function watchForFilePage() {
  if (fallbackTimer !== null) window.clearInterval(fallbackTimer)
  let tries = 0
  fallbackTimer = window.setInterval(() => {
    tries += 1
    const backstage = frameEl.value?.contentDocument?.querySelector('.rb-backstage:not([hidden])')
    if (backstage) {
      if (fallbackTimer !== null) window.clearInterval(fallbackTimer)
      fallbackTimer = null
      return
    }
    if (tries >= 12) {
      if (fallbackTimer !== null) window.clearInterval(fallbackTimer)
      fallbackTimer = null
      fallback.value = true
    }
  }, 1000)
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
  // OpenCalc's editor has no File backstage — `?landing=1` opens a blank
  // workbook. The Suite file list is the app's landing page; the engine frame
  // is only mounted when a document is actually opened (OpenCalcSheet).
  fallback.value = true
  try {
    await loadFiles()
  } finally {
    loading.value = false
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('message', onMessage)
  if (fallbackTimer !== null) window.clearTimeout(fallbackTimer)
  fallbackTimer = null
  wiredFrame = null
})
</script>
