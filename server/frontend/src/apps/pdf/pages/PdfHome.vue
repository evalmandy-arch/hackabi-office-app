<template>
  <div class="relative flex h-full w-full flex-col overflow-hidden bg-surface-base">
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

    <main class="min-h-0 flex-1">
      <!-- pdfcraft runs in same-document host mode. There is no Suite landing
           page: the PDF app opens straight into the engine, and Drive files
           arrive as ?file= deep links (which open automatically). -->
      <canvas
        ref="canvas"
        id="pdfcraft"
        data-host="page"
        class="block h-full w-full"
      />
    </main>

    <!-- The same Suite AI dock as the other WASM editors. PdfCraft has no
         document text bridge, so this is a chat-only assistant. -->
    <EditorAiHost
      :id="deepLinkFile"
      :name="String(route.query.name || '')"
      editor="pdf"
      :can-write="false"
    />
  </div>
</template>

<script setup lang="ts">
import { Button, call, toast } from 'frappe-ui'
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import EditorAiHost from '@/components/office/EditorAiHost.vue'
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
  error.value = ''
  try {
    let bytes: ArrayBuffer
    try {
      const response = await fetch(
        `/api/method/suite.drive.api.files.get_file_content?entity_name=${encodeURIComponent(name)}&trigger_download=0`,
        { credentials: 'same-origin' },
      )
      if (!response.ok) throw new Error(`Drive returned ${response.status}`)
      bytes = await response.arrayBuffer()
    } catch (cause) {
      const local = await readDocument(name).catch(() => undefined)
      if (!local) throw cause
      bytes = local.bytes
      offlineNotice.value = 'Working from your offline copy.'
    }
    void remember(bytes, name)
    el.dispatchEvent(new CustomEvent('pdfcraft:open', { detail: { name, bytes } }))
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Could not open that PDF.'
  }
}

async function onReady(): Promise<void> {
  ready.value = true
  // Drive opens PDFs at /pdf?file=<id>, which loads straight into the engine.
  if (deepLinkFile) await openSelected(deepLinkFile)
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
  if (!navigator.onLine || !deepLinkFile) return
  const pending = (await queuedSaves()).filter((item) => item.fileId === deepLinkFile)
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
  window.addEventListener('beforeunload', warnBeforeUnload)
  window.addEventListener('online', syncQueue)
  void updateQueueCount()
  void syncQueue()
  el.addEventListener('pdfcraft:ready', onReady)
  el.addEventListener('pdfcraft:save', onSave)
  el.addEventListener('pdfcraft:dirty', onDirty)
  el.addEventListener('pdfcraft:failed', onFailed)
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
