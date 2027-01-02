<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-surface-white">
    <div class="relative flex-1 overflow-hidden">
      <iframe
        v-if="frameSrc"
        ref="frameEl"
        class="h-full w-full border-0"
        title="OpenPresent presentation"
        :sandbox="sandbox"
        :src="frameSrc"
        allow="fullscreen"
        @load="onFrameLoad"
      />
      <div
        v-if="conflict"
        class="absolute inset-x-0 top-0 z-10 flex items-center justify-between gap-3 border-b border-outline-amber-1 bg-surface-amber-1 px-4 py-2 text-sm text-ink-amber-7"
      >
        <span>
          Someone else saved this presentation. Your edits are still here, but they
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
            This presentation could not be opened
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
        editor="present"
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
 * A PPTX deck opened with OpenPresent — CasualOffice's Rust/WASM port of the
 * PowerPoint-for-the-web shell, served at /assets/suite/unified/pptx/.
 *
 * OpenPresent has no custom element, but it has the seam its desktop shell
 * uses: `window.__openpresentNative.save(bytes, ext, name)` and
 * `globalThis.openpresentEditor.openDeck(name, bytes)`. The build injects
 * `hosts/openpresent/suite-host.js` into its `editor.html`, and that file
 * implements those hooks over postMessage. Nothing upstream is modified.
 *
 * What is stored: `File > Save` / Ctrl+S while the deck on screen is the file
 * this page opened. Save As, Download a Copy and exports download to the
 * device — uploading them would overwrite the deck with a PDF.
 */
const props = defineProps<{ id: string; slug?: string }>()

const frameEl = ref<HTMLIFrameElement | null>(null)

// The engine's Save As / Download a Copy / exports download through an anchor
// inside the frame; Chromium needs this permission or they silently vanish.
const sandbox = 'allow-scripts allow-same-origin allow-modals allow-downloads'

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
    engineRoot: '/assets/suite/unified/pptx',
    framePage: 'editor.html',
    frameQuery: '?mode=wopi',
    saveEndpoint: 'suite.drive.api.unified.save_pptx',
    formats: ['pptx', 'pptm'],
    mime: 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    label: 'PPTX',
    noun: 'presentation',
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
