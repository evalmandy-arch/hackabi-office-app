<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-surface-base">
    <div v-if="error" class="shrink-0 border-b border-outline-red-2 bg-surface-red-1 px-4 py-2 text-p-sm text-ink-red-7">
      {{ error }}
    </div>
    <div v-if="savedName" class="shrink-0 border-b border-outline-green-2 bg-surface-green-1 px-4 py-2 text-p-sm text-ink-green-7">
      Saved to Drive as {{ savedName }}.
    </div>
    <div v-if="offlineNotice || offlineQueued" class="flex shrink-0 items-center gap-2 border-b border-outline-gray-2 bg-surface-base px-4 py-2 text-p-sm text-ink-gray-7">
      <span class="min-w-0 flex-1">{{ offlineNotice || `${offlineQueued} edit(s) waiting to sync.` }}</span>
      <Button v-if="offlineQueued" variant="outline" @click="syncQueue">Sync now</Button>
    </div>

    <main class="relative min-h-0 flex-1">
      <!-- pdfcraft runs in same-document host mode: its original UI draws into
           this canvas, while the Suite shell keeps the chrome and session. -->
      <canvas
        ref="canvas"
        id="pdfcraft"
        data-host="page"
        class="block h-full w-full"
      />
      <!-- Drive is the file list for PDF too. Clicking a row sends the bytes
           straight to pdfcraft; there is no download/redirect prompt. -->
      <div v-if="showOpen" class="absolute inset-0 z-10 flex flex-col bg-surface-base">
        <header class="shrink-0 border-b border-outline-gray-1 px-4 py-3 sm:px-6">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div class="min-w-0">
              <h1 class="truncate text-lg font-semibold text-ink-gray-9">PDF</h1>
              <p class="truncate text-sm text-ink-gray-5">Open a PDF from Drive, or add one from your device.</p>
            </div>
            <div class="flex items-center gap-2">
              <Button variant="outline" :loading="loading" @click="refresh">Refresh</Button>
              <Button variant="solid" :loading="uploading" @click="pickDevice">Open from device</Button>
            </div>
          </div>
        </header>
        <div class="min-h-0 flex-1 overflow-auto p-4 sm:p-6">
          <div v-if="loading && !files.length" class="py-10 text-sm text-ink-gray-5">Loading PDFs…</div>
          <div v-else-if="!files.length" class="rounded-4 border border-outline-gray-1 p-10 text-center text-sm text-ink-gray-6">
            No PDFs in Drive yet.
          </div>
          <ul v-else class="divide-y divide-outline-gray-1 overflow-hidden rounded-4 border border-outline-gray-1 bg-surface-white shadow-sm">
            <li v-for="row in files" :key="row.name">
              <button type="button" class="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-surface-gray-1" @click="openDriveFile(row.name)">
                <span class="min-w-0 flex-1 truncate font-medium text-ink-gray-8">{{ row.file_name }}</span>
              </button>
            </li>
          </ul>
        </div>
      </div>
      <button
        v-else
        type="button"
        class="absolute left-4 top-4 z-20 rounded-md bg-surface-base px-3 py-2 text-xs shadow-md"
        @click="showOpen = true"
      >
        Open
      </button>
      <input ref="deviceInput" type="file" class="hidden" :accept="deviceAccept" @change="onDeviceFile" />
    </main>
  </div>
</template>

<script setup lang="ts">
import { Button, call, toast } from 'frappe-ui'
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import { useOfficeDeviceOpen, useOfficeDriveList } from '@/utils/officeDrive'
import {
  enqueueSave,
  queuedSaves,
  readDocument,
  rememberDocument,
  removeQueuedSave,
} from '@/utils/offlineDocuments'

const GLUE = '/assets/suite/frontend/pdfcraft/pdfcraft-web-c0a95e1af84f3780.js'
const WASM = '/assets/suite/frontend/pdfcraft/pdfcraft-web-c0a95e1af84f3780_bg.wasm'

const route = useRoute()
const canvas = ref<HTMLCanvasElement | null>(null)
const {
  files,
  loading,
  refresh: loadFiles,
  startAutoSync,
} = useOfficeDriveList('pdf')
const showOpen = ref(true)
const pendingOpen = ref('')
const deviceInput = ref<HTMLInputElement | null>(null)
// Do not preselect a file: the app opens on the Drive list.
// Only an explicit ?file= deep link opens a document automatically.
const selected = ref('')
const ready = ref(false)
const error = ref('')
const savedName = ref('')
const dirty = ref(false)
const offlineNotice = ref('')
const offlineQueued = ref(0)
const deepLinkFile = String(route.query.file || '')

let disposed = false

function toBase64(bytes: ArrayBuffer): string {
  const view = new Uint8Array(bytes)
  let binary = ''
  const chunk = 0x8000
  for (let i = 0; i < view.length; i += chunk) {
    binary += String.fromCharCode(...view.subarray(i, i + chunk))
  }
  return btoa(binary)
}

async function updateQueueCount(): Promise<void> {
  offlineQueued.value = (await queuedSaves()).filter((item) => item.fileId === deepLinkFile).length
}

async function remember(bytes: ArrayBuffer, name: string): Promise<void> {
  await rememberDocument({
    id: deepLinkFile || name,
    name: deepLinkFile || name,
    fileName: name,
    revision: '',
    bytes,
    engineBuild: '',
    canWrite: true,
    savedAt: Date.now(),
    app: 'pdf',
  })
}

async function openSelected(name = selected.value): Promise<void> {
  const el = canvas.value
  if (!el || !name || !ready.value) return
  selected.value = name
  const row = files.value.find((item) => item.name === name)
  error.value = ''
  try {
    let bytes: ArrayBuffer
    try {
      const response = await fetch(
        `/api/method/suite.drive.api.files.get_file_content?entity_name=${encodeURIComponent(selected.value)}&trigger_download=0`,
        { credentials: 'same-origin' },
      )
      if (!response.ok) throw new Error(`Drive returned ${response.status}`)
      bytes = await response.arrayBuffer()
    } catch (cause) {
      const local = await readDocument(selected.value).catch(() => undefined)
      if (!local) throw cause
      bytes = local.bytes
      offlineNotice.value = 'Working from your offline copy.'
    }
    const name = row?.file_name || 'document.pdf'
    void remember(bytes, name)
    el.dispatchEvent(new CustomEvent('pdfcraft:open', { detail: { name, bytes } }))
    showOpen.value = false
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Could not open that PDF.'
  }
}

function openDriveFile(name: string): void {
  if (!ready.value) {
    pendingOpen.value = name
    return
  }
  void openSelected(name)
}

async function onReady(): Promise<void> {
  ready.value = true
  // The Drive list is the home screen. A deep link from Drive, or a file the
  // visitor just picked, opens straight into pdfcraft on boot.
  const target = pendingOpen.value || deepLinkFile
  if (target) await openSelected(target)
}

const { accept: deviceAccept, uploading, openFromDevice } = useOfficeDeviceOpen('pdf', async (entry) => {
  await loadFiles()
  toast.success(`${entry.file_name} added to Drive`)
  openDriveFile(entry.name)
})

function pickDevice(): void {
  deviceInput.value?.click()
}

function onDeviceFile(event: Event) {
  const input = event.target as HTMLInputElement
  const picked = input.files?.[0]
  input.value = ''
  void openFromDevice(picked).catch((cause) => {
    toast.error(cause instanceof Error ? cause.message : 'Could not open that PDF.')
  })
}

async function onSave(event: Event): Promise<void> {
  const detail = (event as CustomEvent).detail || {}
  const bytes = detail.bytes as ArrayBuffer
  const name = detail.name || 'document.pdf'
  try {
    const result = (await call('suite.suite_core.api.pdf.save_bytes', {
      name,
      data: toBase64(bytes),
      parent: null,
    })) as { file_name: string }
    savedName.value = result.file_name
    await remember(bytes, name)
    await loadFiles()
    toast.success('PDF saved to Drive.')
  } catch (cause) {
    if (!navigator.onLine || cause instanceof TypeError) {
      await remember(bytes, name)
      await enqueueSave({
        id: crypto.randomUUID(),
        fileId: deepLinkFile || name,
        fileName: name,
        bytes,
        revision: '',
        createdAt: Date.now(),
      })
      await updateQueueCount()
      offlineNotice.value = 'Saved on this device — it will sync when you are back online.'
      return
    }
    error.value = cause instanceof Error ? cause.message : 'Could not save this PDF.'
  }
}

async function syncQueue(): Promise<void> {
  if (!navigator.onLine) return
  const pending = (await queuedSaves()).filter((item) => item.fileId === (deepLinkFile || item.fileId))
  for (const item of pending) {
    try {
      const result = (await call('suite.suite_core.api.pdf.save_bytes', {
        name: item.fileName,
        data: toBase64(item.bytes),
        parent: null,
      })) as { file_name: string }
      savedName.value = result.file_name
      await removeQueuedSave(item.id)
      await remember(item.bytes, item.fileName)
    } catch (cause) {
      if (!navigator.onLine || cause instanceof TypeError) break
      error.value = cause instanceof Error ? cause.message : 'Could not sync a local PDF.'
      break
    }
  }
  await updateQueueCount()
  if (!offlineQueued.value) offlineNotice.value = ''
}

function onDirty(event: Event): void {
  dirty.value = Boolean((event as CustomEvent).detail?.dirty)
}

function onFailed(event: Event): void {
  error.value = String((event as CustomEvent).detail?.error || 'pdfcraft could not start.')
}

function warnBeforeUnload(event: BeforeUnloadEvent): void {
  if (!dirty.value) return
  event.preventDefault()
  event.returnValue = ''
}

onMounted(async () => {
  const el = canvas.value
  if (!el) return
  startAutoSync()
  window.addEventListener('beforeunload', warnBeforeUnload)
  window.addEventListener('online', syncQueue)
  void updateQueueCount()
  void syncQueue()
  el.addEventListener('pdfcraft:ready', onReady)
  el.addEventListener('pdfcraft:save', onSave)
  el.addEventListener('pdfcraft:dirty', onDirty)
  el.addEventListener('pdfcraft:failed', onFailed)
  await loadFiles()
  try {
    const glue = (await import(/* @vite-ignore */ GLUE)) as {
      default: (options: { module_or_path: string }) => Promise<unknown>
    }
    if (disposed) return
    await glue.default({ module_or_path: WASM })
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Could not load pdfcraft.'
  }
})

onBeforeUnmount(() => {
  disposed = true
  window.removeEventListener('beforeunload', warnBeforeUnload)
  window.removeEventListener('online', syncQueue)
  const el = canvas.value
  if (!el) return
  el.removeEventListener('pdfcraft:ready', onReady)
  el.removeEventListener('pdfcraft:save', onSave)
  el.removeEventListener('pdfcraft:dirty', onDirty)
  el.removeEventListener('pdfcraft:failed', onFailed)
})
</script>
