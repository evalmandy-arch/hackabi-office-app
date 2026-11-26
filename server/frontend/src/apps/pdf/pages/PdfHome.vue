<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-surface-base">
    <header class="flex shrink-0 flex-wrap items-center gap-3 border-b border-outline-gray-2 px-4 py-2">
      <SuiteLogo :height="20" />
      <div class="min-w-0">
        <h1 class="truncate text-base-semibold text-ink-gray-9">PDF</h1>
        <p class="truncate text-p-sm text-ink-gray-5">
          Powered by pdfcraft · your Drive documents, edited in place.
        </p>
      </div>
      <div class="ml-auto flex items-center gap-2">
        <select
          v-model="selected"
          class="max-w-56 rounded-6 border border-outline-gray-2 bg-surface-base px-2 py-1.5 text-p-sm"
          :disabled="!ready"
          @change="openSelected"
        >
          <option value="">Choose a PDF from Drive…</option>
          <option v-for="row in files" :key="row.name" :value="row.name">
            {{ row.file_name }}
          </option>
        </select>
        <button
          type="button"
          class="rounded-6 border border-outline-gray-2 px-3 py-1.5 text-p-sm text-ink-gray-7 hover:bg-surface-gray-1 disabled:opacity-50"
          :disabled="!ready || !selected"
          @click="openSelected"
        >
          Open in pdfcraft
        </button>
        <button
          type="button"
          class="rounded-6 bg-[#001F54] px-3 py-1.5 text-p-sm text-white hover:bg-[#4682B4] disabled:opacity-50"
          :disabled="!ready || creating"
          @click="createNew"
        >
          {{ creating ? 'Creating…' : 'New' }}
        </button>
      </div>
    </header>

    <div v-if="error" class="shrink-0 border-b border-outline-red-2 bg-surface-red-1 px-4 py-2 text-p-sm text-ink-red-7">
      {{ error }}
    </div>
    <div v-if="savedName" class="shrink-0 border-b border-outline-green-2 bg-surface-green-1 px-4 py-2 text-p-sm text-ink-green-7">
      Saved to Drive as {{ savedName }}.
    </div>

    <main class="min-h-0 flex-1">
      <!-- pdfcraft runs in same-document host mode: its original UI draws into
           this canvas, while the Suite shell keeps the chrome and session. -->
      <canvas
        ref="canvas"
        id="pdfcraft"
        data-host="page"
        class="block h-full w-full"
      />
    </main>
  </div>
</template>

<script setup lang="ts">
import { call, toast } from 'frappe-ui'
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import SuiteLogo from '@/components/SuiteLogo.vue'

type DriveRow = { name: string; file_name: string }

const GLUE = '/assets/suite/frontend/pdfcraft/pdfcraft-web-c0a95e1af84f3780.js'
const WASM = '/assets/suite/frontend/pdfcraft/pdfcraft-web-c0a95e1af84f3780_bg.wasm'

const route = useRoute()
const canvas = ref<HTMLCanvasElement | null>(null)
const files = ref<DriveRow[]>([])
// Do not preselect a file: the app opens on pdfcraft's home screen.
// Only an explicit ?file= deep link opens a document automatically.
const selected = ref('')
const ready = ref(false)
const error = ref('')
const savedName = ref('')
const dirty = ref(false)
const creating = ref(false)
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

async function loadFiles(): Promise<void> {
  try {
    const rows = await call('suite.drive.api.office.list_files', { kind: 'pdf', limit: 200 })
    files.value = (rows || []) as DriveRow[]
  } catch {
    files.value = []
  }
}

async function openSelected(): Promise<void> {
  const el = canvas.value
  if (!el || !selected.value || !ready.value) return
  const row = files.value.find((item) => item.name === selected.value)
  error.value = ''
  try {
    const response = await fetch(
      `/api/method/suite.drive.api.files.get_file_content?entity_name=${encodeURIComponent(selected.value)}&trigger_download=0`,
      { credentials: 'same-origin' },
    )
    if (!response.ok) throw new Error(`Drive returned ${response.status}`)
    const bytes = await response.arrayBuffer()
    el.dispatchEvent(new CustomEvent('pdfcraft:open', {
      detail: { name: row?.file_name || 'document.pdf', bytes },
    }))
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Could not open that PDF.'
  }
}

async function onReady(): Promise<void> {
  ready.value = true
  // Home stays visible with pdfcraft's recommended tools. An explicit link
  // (from Drive or another app) is the only reason to open a file on boot.
  if (deepLinkFile) {
    selected.value = deepLinkFile
    await openSelected()
  }
}

async function createNew(): Promise<void> {
  creating.value = true
  error.value = ''
  try {
    const created = (await call('suite.drive.api.office.create', { kind: 'pdf' })) as {
      name: string
      file_name: string
    }
    await loadFiles()
    selected.value = created.name
    await openSelected()
    toast.success('Blank PDF created in Drive.')
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Could not create a PDF.'
  } finally {
    creating.value = false
  }
}

async function onSave(event: Event): Promise<void> {
  const detail = (event as CustomEvent).detail || {}
  try {
    const data = toBase64(detail.bytes as ArrayBuffer)
    const result = (await call('suite.suite_core.api.pdf.save_bytes', {
      name: detail.name || 'document.pdf',
      data,
      parent: null,
    })) as { file_name: string }
    savedName.value = result.file_name
    await loadFiles()
    toast.success('PDF saved to Drive.')
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Could not save this PDF.'
  }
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
  const el = canvas.value
  if (!el) return
  el.removeEventListener('pdfcraft:ready', onReady)
  el.removeEventListener('pdfcraft:save', onSave)
  el.removeEventListener('pdfcraft:dirty', onDirty)
  el.removeEventListener('pdfcraft:failed', onFailed)
})
</script>
