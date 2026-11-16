<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-surface-white">
    <div class="flex items-center justify-between border-b px-4 py-2">
      <div class="min-w-0">
        <div class="truncate text-sm font-medium text-ink-gray-9">
          {{ title || 'Document' }}
        </div>
        <div class="text-xs text-ink-gray-5">
          {{ statusText }}
        </div>
      </div>
      <div class="flex items-center gap-2">
        <span v-if="dirty" class="text-xs text-ink-gray-5">Unsaved changes</span>
        <Button v-if="ready" variant="solid" :loading="saving" :disabled="conflict" @click="save">
          Save
        </Button>
      </div>
    </div>

    <div class="relative flex-1 overflow-hidden">
      <div ref="hostEl" class="h-full w-full" />
      <div
        v-if="conflict"
        class="absolute inset-x-0 top-0 z-10 flex items-center justify-between gap-3 border-b border-outline-amber-1 bg-surface-amber-1 px-4 py-2 text-sm text-ink-amber-7"
      >
        <span>Someone else saved this document. Your edits are still here, but they cannot be written over theirs.</span>
        <Button variant="solid" @click="reload">Reload latest</Button>
      </div>
      <div
        v-if="loading"
        class="absolute inset-0 grid place-items-center bg-surface-white/80 text-sm text-ink-gray-6"
      >
        Opening document…
      </div>
      <div
        v-if="error"
        class="absolute inset-0 grid place-items-center bg-surface-white p-6 text-center"
      >
        <div class="max-w-md space-y-2">
          <div class="text-base font-medium text-ink-gray-9">This document could not be opened</div>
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
import {
  mountEditor,
  type EditorHandle,
  type EditorTransport,
} from '@/bridges/editorHost'
import { loadEditorBundle, type EditorBundle } from '@/bridges/loadIsolatedBundle'

/**
 * DOCX documents opened with the Casual Docs engine (isolated React 19 bundle).
 * The Vue host owns authentication and storage; the bundle only sees bytes.
 */

interface DocumentInfo {
  name: string
  file_name: string
  file_size: number
  content_hash: string
  modified: string
}

const props = defineProps<{ id: string; slug?: string }>()

const DOCX_BUNDLE = {
  entry: '/assets/suite/unified/docx/editor.js',
  css: '/assets/suite/unified/docx/editor.css',
}

const DOCX_MIME = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'

const hostEl = ref<HTMLElement | null>(null)
const info = ref<DocumentInfo | null>(null)
const loading = ref(true)
const saving = ref(false)
const dirty = ref(false)
const ready = ref(false)
const error = ref('')
/** The file moved on the server; nothing may be written until it is reloaded. */
const conflict = ref(false)
const bundle = ref<EditorBundle | null>(null)

let handle: EditorHandle | null = null
let revision = ''

const title = computed(() => info.value?.file_name?.replace(/\.docx$/i, '') || '')
const statusText = computed(() => {
  if (error.value) return 'Not available'
  if (loading.value) return 'Loading'
  return `DOCX · ${Math.round((info.value?.file_size || 0) / 1024)} KB`
})

/**
 * The shell injects the token as `window.csrf_token` (see index.html and
 * `utils/useChunkedUpload.ts`); `window.frappe` does not exist in this SPA.
 * Reading the wrong global sent an empty header and Frappe answered every save
 * with CSRFTokenError — the file never moved, so the failure looked like a
 * broken editor rather than a broken request.
 *
 * The literal `{{ csrf_token }}` is what an unrendered template leaves behind;
 * sending that would fail the same way, so an unsubstituted value counts as
 * absent.
 */
function csrfToken(): string {
  const token = window.csrf_token || ''
  return token === '{{ csrf_token }}' ? '' : token
}

/** Re-read size/hash after a save so the header is not stale. Never fatal. */
async function refreshInfo(): Promise<void> {
  try {
    info.value = await call('suite.drive.api.unified.document_info', { file: props.id })
  } catch {
    // The save already succeeded; a stale header is not worth an error banner.
  }
}

async function readDocument(): Promise<ArrayBuffer> {
  const response = await fetch(
    `/api/method/suite.drive.api.files.get_file_content?entity_name=${encodeURIComponent(props.id)}&trigger_download=0`,
    { credentials: 'include', headers: { Accept: 'application/octet-stream' }, cache: 'no-store' },
  )
  if (!response.ok) {
    throw new Error(`Could not fetch the document (${response.status})`)
  }
  return response.arrayBuffer()
}

async function writeDocument(
  bytes: Uint8Array,
  meta: { revision: string | null },
): Promise<{ revision: string; contentHash?: string }> {
  const form = new FormData()
  // A copy, so the editor keeps its own buffer valid after the request.
  form.append('document', new Blob([bytes.slice()], { type: DOCX_MIME }), saveName())

  const params = new URLSearchParams({ file: props.id })
  if (meta.revision) params.set('expected_content_hash', meta.revision)

  const response = await fetch(`/api/method/suite.drive.api.unified.save_docx?${params}`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'X-Frappe-CSRF-Token': csrfToken() },
    body: form,
  })

  const payload = await response.json().catch(() => ({}))
  if (!response.ok || payload.exc) {
    throw new Error(saveErrorMessage(payload, response.status))
  }

  const result = payload.message || {}
  await refreshInfo()
  return { revision: result.content_hash || '', contentHash: result.content_hash }
}

function saveName(): string {
  return info.value?.file_name || 'document.docx'
}

/**
 * Frappe wraps thrown messages in `_server_messages` (a JSON string of JSON
 * strings). Surface the human sentence, never the envelope.
 */
function saveErrorMessage(payload: Record<string, unknown>, status: number): string {
  const raw = payload._server_messages || payload.exception
  if (typeof raw === 'string' && raw.trim().startsWith('[')) {
    try {
      const [first] = JSON.parse(raw) as string[]
      const parsed = JSON.parse(first) as { message?: string }
      if (parsed.message) return parsed.message.replace(/<[^>]+>/g, '')
    } catch {
      // fall through to the generic message
    }
  }
  if (payload.exc_type === 'PermissionError') {
    return 'You do not have permission to change this file.'
  }
  return `The document could not be saved (${status}).`
}

async function save() {
  if (!handle?.save || conflict.value) return
  saving.value = true
  try {
    await handle.save()
    dirty.value = false
  } catch (cause) {
    const message = cause instanceof Error ? cause.message : 'The document could not be saved.'
    // A conflict is not an error to dismiss: the edits are still in the editor
    // and the only safe next step is to reload the newer version.
    if (/changed on the server/i.test(message)) {
      conflict.value = true
      return
    }
    toast.error(message)
  } finally {
    saving.value = false
  }
}

async function open() {
  loading.value = true
  error.value = ''
  dirty.value = false
  ready.value = false
  conflict.value = false

  try {
    info.value = await call('suite.drive.api.unified.document_info', { file: props.id })
    revision = info.value?.content_hash || ''

    const transport: EditorTransport = {
      read: readDocument,
      write: async (bytes, meta) => {
        const result = await writeDocument(bytes, { revision: meta.revision ?? revision })
        revision = result.revision
        return result
      },
    }

    const loadedBundle = await loadEditorBundle(DOCX_BUNDLE)
    bundle.value = loadedBundle
    if (!hostEl.value) throw new Error('Editor container is missing')

    handle = await mountEditor(
      hostEl.value,
      {
        resourceType: 'File',
        resourceId: props.id,
        revision,
        mode: 'edit',
        theme: 'system',
        locale: navigator.language || 'en',
        title: info.value?.file_name || '',
      },
      transport,
      loadedBundle.mount,
      (event) => {
        if (event.type === 'dirty') dirty.value = event.dirty
        if (event.type === 'saved') {
          revision = event.revision
          dirty.value = false
        }
        // The editor's own Cmd/Ctrl+S path swallows the write error and
        // reports it as a generic 'error' event, so route that same message to
        // the conflict banner rather than the full-screen error panel; only we
        // know it is a save conflict, and the user's edits must stay on screen.
        if (event.type === 'error') {
          if (/changed on the server/i.test(event.message)) conflict.value = true
          else error.value = event.message
        }
        if (event.type === 'ready') ready.value = true
      },
    )
    ready.value = true
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Unable to open this document'
  } finally {
    loading.value = false
  }
}

async function reload() {
  await handle?.dispose()
  handle = null
  bundle.value = null
  hostEl.value?.replaceChildren()
  await open()
}

/**
 * Closing the tab with unsaved edits should ask first: the editor holds the
 * only copy until Save succeeds, and a silent loss here looks like the product
 * ate the document.
 */
function warnBeforeUnload(event: BeforeUnloadEvent) {
  if (!dirty.value) return
  event.preventDefault()
  event.returnValue = ''
}

onMounted(() => {
  window.addEventListener('beforeunload', warnBeforeUnload)
  void open()
})

onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', warnBeforeUnload)
  void handle?.dispose()
  handle = null
})
</script>
