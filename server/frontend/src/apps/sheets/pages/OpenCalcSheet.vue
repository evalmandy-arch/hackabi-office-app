<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-surface-white">
    <div class="relative flex-1 overflow-hidden">
      <iframe
        v-if="frameSrc"
        ref="frameEl"
        class="h-full w-full border-0"
        title="OpenCalc spreadsheet"
        :sandbox="sandbox"
        :src="frameSrc"
        @load="onFrameLoad"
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
      <MobileQuickView
        v-if="quickView && props.id"
        :id="props.id"
        :label="info?.file_name || ''"
        @edit="startEditing"
      />
      <EditorLoading :loading="loading" :label="loadingLabel" />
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
      <OfflineStatus
        :notice="notice"
        :queued="offlineQueued"
        :conflict="conflict"
        @sync="syncQueue"
      />
      <EditorAiHost
        :id="props.id"
        :name="info?.file_name || ''"
        editor="sheets"
        :can-write="canWrite"
        :write="write"
        :read="readContext"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { Button } from 'frappe-ui'
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'

import EditorAiHost from '@/components/office/EditorAiHost.vue'
import EditorLoading from '@/components/office/EditorLoading.vue'
import MobileQuickView from '@/components/office/MobileQuickView.vue'
import { isEditForced, shouldUseQuickView } from '@/utils/mobileQuickView'
import OfflineStatus from '@/components/office/OfflineStatus.vue'
import { useOfficeEngine } from '@/utils/officeEngine'
import { confirmLeave } from '@/utils/confirmLeave'
import { hideEngineAiSettings } from '@/utils/engineAiUi'

/**
 * An XLSX workbook opened with OpenCalc — CasualOffice's Rust/WASM engine,
 * served as static assets at /assets/suite/unified/xlsx/.
 *
 * The frame is OpenCalc's own `editor.html`, the same arrangement Slides uses
 * for OpenPresent: its header, ribbon, status bar, presence rail and the
 * engine-side AI dock are the page, and `hosts/opencalc/editor-host.js`
 * implements the `suiteOffice` contract over `window.opencalcEditor`. The
 * element page (`suite.html`) is still built and still speaks the same
 * contract; `?mode=wopi` is what tells the engine the host owns this document,
 * so it withdraws its own New/Open/Save/Download commands.
 *
 * Drive, permissions and the conflict check are unchanged and live here. Every
 * save still goes through `useOfficeEngine`'s one `writeBytes` path.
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

function onFrameLoad() {
  hideEngineAiSettings(frameEl.value)
}

const {
  loading,
  error,
  conflict,
  dirty,
  notice,
  offlineQueued,
  syncQueue,
  info,
  canWrite,
  write,
  readContext,
  frameSrc,
  loadingLabel,
  open,
  reload,
  mount,
  unmount,
} = useOfficeEngine(
  {
    id: props.id,
    engineRoot: '/assets/suite/unified/xlsx',
    framePage: 'editor.html',
    // The engine's own preset for "a host owns the document and the editor is
    // the frame": branded chrome stays, New/Open/Save/Download go. Passed on the
    // URL so the page is never briefly standalone before the bridge speaks.
    frameQuery: '?mode=wopi',
    saveEndpoint: 'suite.drive.api.unified.save_xlsx',
    formats: ['xlsx'],
    mime: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    label: 'XLSX',
    noun: 'spreadsheet',
  },
  frameEl,
)

onBeforeRouteLeave(async () => !dirty.value || confirmLeave())

const quickView = ref(
  shouldUseQuickView({
    hasId: Boolean(props.id),
    width: window.innerWidth,
    coarsePointer: Boolean(window.matchMedia?.('(pointer: coarse)')?.matches),
    forceEdit: isEditForced(window.location.search),
  }),
)

function startEditing() {
  quickView.value = false
  void open()
}

onMounted(() => {
  mount()
  if (!quickView.value) void open()
})

onBeforeUnmount(unmount)
</script>
