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
      />
      <div
        v-if="loading"
        class="absolute inset-0 grid place-items-center bg-surface-white/80 text-sm text-ink-gray-6"
      >
        {{ loadingLabel }}
      </div>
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

      <!-- Drive-backed file page/landing: shown until the engine's own File page
           natively lists Drive documents. Kept visually consistent with the
           other Office app entries. -->
      <div v-if="ready" class="absolute inset-0 z-10 flex flex-col bg-surface-white">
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
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

const router = useRouter()
const frameEl = ref<HTMLIFrameElement | null>(null)
const frameSrc = ref('')
const loading = ref(true)
const ready = ref(false)
const error = ref('')
const loadingLabel = ref('Starting Sheets…')
const files = ref<any[]>([])
const filesLoading = ref(false)
const creating = ref(false)

const sandbox = 'allow-scripts allow-same-origin'
const ENGINE_ROOT = '/assets/suite/unified/xlsx'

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
    const result = await call('suite.drive.api.office.list_files', { kind: 'cell', limit: 200 })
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

function reload() { window.location.reload() }

onMounted(async () => {
  try {
    frameSrc.value = await resolveFrameSrc()
    await loadFiles()
    ready.value = true
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Unable to start Sheets'
  } finally {
    loading.value = false
  }
})
</script>
