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
 * Sheets entry. The WASM OpenCalc engine is mounted directly, like Writer and
 * Present: `?landing=1` opens a blank workbook in the engine itself. There is
 * no host-drawn file list. Drive stays the source of truth for files; the
 * engine's host bridge can still send `suite-drive-open`/`suite-drive-create`
 * events back here, and this page owns the route because it owns the URL.
 */

const router = useRouter()
const frameEl = ref<HTMLIFrameElement | null>(null)
const frameSrc = ref('')
const loading = ref(true)
const error = ref('')
const loadingLabel = ref('Starting Sheets…')
const files = ref<any[]>([])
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
  try {
    const result = await getMethodCached<unknown[]>('suite.drive.api.office.list_files', { kind: 'cell', limit: 200 })
    files.value = Array.isArray(result) ? result : []
  } catch {
    files.value = []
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

/** The engine is up: hand it Drive's list for its own File/Open page. */
function onEngineReady() {
  loading.value = false
  postToFrame({ type: 'driveFiles', files: files.value })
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
  try {
    await loadFiles()
    frameSrc.value = await resolveFrameSrc()
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Unable to start Sheets'
    loading.value = false
    return
  }
  // The engine renders progressively once the frame is mounted.
  setTimeout(() => { loading.value = false }, 300)
})

onBeforeUnmount(() => {
  window.removeEventListener('message', onMessage)
  wiredFrame = null
})
</script>
