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
      <EditorAiHost id="" name="Sheets" editor="sheets" :can-write="false" />
      <!-- File ▸ Open inside the engine lists Drive; this entry stays available
           for a file that lives only on this device. -->
      <button
        type="button"
        class="absolute bottom-4 left-4 z-20 rounded-md bg-surface-base px-3 py-2 text-xs shadow-md"
        :disabled="uploading"
        @click="deviceInput?.click()"
      >
        {{ uploading ? 'Adding…' : 'Open from device' }}
      </button>
      <input ref="deviceInput" type="file" class="hidden" :accept="deviceAccept" @change="onDeviceFile" />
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
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { resolveEngineFrameSrc } from '@/utils/officeEngine'
import { useOfficeDeviceOpen, useOfficeDriveList } from '@/utils/officeDrive'
import EditorAiHost from '@/components/office/EditorAiHost.vue'
import EditorLoading from '@/components/office/EditorLoading.vue'

/**
 * The Sheets tile opens OpenCalc directly on a blank workbook. Drive remains
 * the single file store: the list is posted into the engine, so File ▸ Open
 * shows the user's workbooks, and new files appear there within seconds.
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
const { files, refresh: loadFiles, startAutoSync } = useOfficeDriveList('sheets')
const deviceInput = ref<HTMLInputElement | null>(null)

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

function openFile(file: { name?: string; file_name?: string }) {
  if (!file?.name) return
  router.push({ name: 'sheets-open-calc', params: { id: file.name, slug: slugFor(file.file_name || '') } })
}

function postToFrame(message: Record<string, unknown>) {
  try {
    frameEl.value?.contentWindow?.postMessage({ suite: CHANNEL, ...message }, window.location.origin)
  } catch {
    // The frame left; the next `ready` asks again.
  }
}

function onEngineReady() {
  frameReady.value = true
  loading.value = false
  postToFrame({ type: 'driveFiles', files: files.value })
}

// The Drive list is polled; send every refresh into the engine so its File ▸
// Open page stays current without a page reload.
watch(files, (rows) => {
  if (frameReady.value) postToFrame({ type: 'driveFiles', files: rows })
})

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

function onMessage(event: MessageEvent) {
  if (event.origin !== window.location.origin) return
  if (frameEl.value && event.source !== frameEl.value.contentWindow) return
  const data = (event.data || {}) as { suite?: string; type?: string; message?: string }
  if (data.suite !== CHANNEL) return
  if (data.type === 'ready') {
    onEngineReady()
  } else if (data.type === 'error' && loading.value) {
    error.value = data.message || 'The editor could not start.'
    loading.value = false
  }
}

function onFrameLoad() {
  const win = frameEl.value?.contentWindow
  if (!win || win.location.href === 'about:blank' || wiredFrame === win) return
  wiredFrame = win
  win.addEventListener('suite-drive-open', (event: Event) => {
    const detail = (event as CustomEvent).detail
    if (detail) openFile(detail)
  })
  win.addEventListener('suite-drive-create', () => {
    void call('suite.drive.api.office.create', { kind: 'xlsx' }).then((result: any) => {
      if (result?.name) openFile(result)
    }).catch((cause) => {
      toast.error(cause instanceof Error ? cause.message : 'Could not create the spreadsheet.')
    })
  })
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
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('message', onMessage)
  wiredFrame = null
})
</script>
