<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-surface-white">
    <div class="flex items-center justify-between border-b px-4 py-2">
      <div class="min-w-0">
        <div class="truncate text-sm font-medium text-ink-gray-9">
          {{ title || 'Spreadsheet' }}
        </div>
        <div class="text-xs text-ink-gray-5">
          {{ statusText }}
        </div>
      </div>
      <div class="flex items-center gap-2">
        <span v-if="dirty" class="text-xs text-ink-gray-5">Unsaved changes</span>
        <EngineShareButton :file="props.id" :file-name="title || 'spreadsheet'" />
        <Button variant="subtle" title="Print this spreadsheet" @click="printSheet">Print</Button>
        <EngineAiButton :file="props.id" :file-name="title || 'spreadsheet'" />
        <Button
          v-if="ready"
          variant="solid"
          :loading="saving"
          :disabled="conflict || !canWrite"
          title="Save to Drive"
          @click="save"
        >
          Save
        </Button>
      </div>
    </div>

    <div class="relative flex-1 overflow-hidden">
      <iframe
        v-if="frameSrc"
        ref="frameEl"
        class="h-full w-full border-0"
        title="OpenCalc spreadsheet"
        :sandbox="sandbox"
        :src="frameSrc"
      />
      <div
        v-if="conflict"
        class="absolute inset-x-0 top-0 z-10 flex items-center justify-between gap-3 border-b border-outline-amber-1 bg-surface-amber-1 px-4 py-2 text-sm text-ink-amber-7"
      >
        <span>
          Someone else saved this spreadsheet. Your edits are still here, but they
          cannot be written over theirs.
        </span>
        <Button variant="solid" @click="reload">Reload latest</Button>
      </div>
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
          <div class="text-base font-medium text-ink-gray-9">
            This spreadsheet could not be opened
          </div>
          <div class="text-sm text-ink-gray-6">{{ error }}</div>
          <Button variant="outline" @click="reload">Try again</Button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Button } from 'frappe-ui'
import { onBeforeUnmount, onMounted, ref } from 'vue'

import EngineAiButton from '@/components/EngineAiButton.vue'
import EngineShareButton from '@/components/EngineShareButton.vue'
import { useOfficeEngine } from '@/utils/officeEngine'

/**
 * An XLSX workbook opened with OpenCalc — CasualOffice's Rust/WASM engine,
 * served as static assets at /assets/suite/unified/xlsx/.
 *
 * OpenCalc ships an embeddable custom element with a real API (`open`, `save`,
 * `on`, `configure`, `commands`), so unlike OpenDoc there is no host-I/O patch:
 * `server/unified_office/hosts/opencalc/` is the entire bridge, and it talks to
 * this page over one small postMessage contract. Drive, permissions and the
 * conflict check are unchanged and live here.
 *
 * This is opt-in per file (`Sheets → Edit in Sheets`), exactly as the Writer
 * engine is: the default open action stays `/office`, and the mobile guard in
 * SheetEditor is untouched.
 */
const props = defineProps<{ id: string; slug?: string }>()

const frameEl = ref<HTMLIFrameElement | null>(null)

// Scripts and same-origin access, and NOT downloads or popups: the engine's own
// file commands are hidden in the frame, so Suite's Save is the only one.
const sandbox = 'allow-scripts allow-same-origin'

const {
  loading,
  saving,
  dirty,
  ready,
  error,
  conflict,
  frameSrc,
  title,
  statusText,
  loadingLabel,
  canWrite,
  open,
  save,
  reload,
  mount,
  unmount,
} = useOfficeEngine(
  {
    id: props.id,
    engineRoot: '/assets/suite/unified/xlsx',
    framePage: 'suite.html',
    saveEndpoint: 'suite.drive.api.unified.save_xlsx',
    formats: ['xlsx'],
    mime: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    label: 'XLSX',
    noun: 'spreadsheet',
  },
  frameEl,
)

/** Browser print, for the sheet as it is laid out in the engine frame. */
function printSheet() {
  window.print()
}

onMounted(() => {
  mount()
  void open()
})

onBeforeUnmount(unmount)
</script>
