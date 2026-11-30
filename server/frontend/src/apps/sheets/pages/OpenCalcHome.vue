<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-surface-white">
    <!--
      Sheets' Open page is drawn by Suite, exactly like Writer, Present and
      PDF. The WASM engine is mounted only on a document route; mounting it
      behind this page made OpenCalc's own File backstage paint through the
      overlay and show two screens at once.
    -->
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
      <div
        v-else-if="!files.length"
        class="rounded-4 border border-outline-gray-1 bg-surface-white p-10 text-center text-sm text-ink-gray-6"
      >
        No spreadsheets in Drive yet.
      </div>
      <ul v-else class="divide-y divide-outline-gray-1 overflow-hidden rounded-4 border border-outline-gray-1 bg-surface-white shadow-sm">
        <li v-for="file in files" :key="file.name">
          <button
            type="button"
            class="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-surface-gray-1 active:bg-surface-gray-2"
            @click="openFile(file)"
          >
            <span class="min-w-0 flex-1 truncate font-medium text-ink-gray-8">{{ file.file_name }}</span>
          </button>
        </li>
      </ul>
    </div>

    <input
      ref="deviceInput"
      type="file"
      class="hidden"
      :accept="deviceAccept"
      @change="onDeviceFile"
    />
    <EditorAiHost id="" name="Sheets" editor="sheets" :can-write="false" />
  </div>
</template>

<script setup lang="ts">
import { Button, call, toast } from 'frappe-ui'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { useOfficeDeviceOpen, useOfficeDriveList } from '@/utils/officeDrive'
import EditorAiHost from '@/components/office/EditorAiHost.vue'

/**
 * Drive is the single source of truth for workbooks. The list refreshes on a
 * timer, on focus and on reconnect, so a file added in Drive appears here
 * without a reload. Opening a row routes to the WASM document page, which is
 * the only place an OpenCalc engine frame is mounted.
 */
const router = useRouter()
const {
  files,
  loading: listLoading,
  refresh: loadFiles,
  startAutoSync,
} = useOfficeDriveList('sheets')
const deviceInput = ref<HTMLInputElement | null>(null)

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

async function createNew() {
  try {
    const result = await call('suite.drive.api.office.create', { kind: 'xlsx' }) as any
    if (result?.name) {
      openFile(result)
    } else if (result?.url) {
      window.location.assign(result.url)
    }
  } catch (cause) {
    toast.error(cause instanceof Error ? cause.message : 'Could not create the spreadsheet.')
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

onMounted(async () => {
  startAutoSync()
  await loadFiles()
})
</script>
