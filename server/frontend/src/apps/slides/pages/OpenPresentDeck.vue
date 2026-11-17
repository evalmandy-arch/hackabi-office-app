<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-surface-white">
    <div class="flex items-center justify-between border-b px-4 py-2">
      <div class="min-w-0">
        <div class="truncate text-sm font-medium text-ink-gray-9">
          {{ title || 'Presentation' }}
        </div>
        <div class="text-xs text-ink-gray-5">
          {{ statusText }}
        </div>
      </div>
      <div class="flex items-center gap-2">
        <span v-if="dirty" class="text-xs text-ink-gray-5">Unsaved changes</span>
        <EngineShareButton :file="props.id" :file-name="title || 'presentation'" />
        <Button variant="subtle" title="Print this presentation" @click="printDeck">Print</Button>
        <EngineAiButton :file="props.id" :file-name="title || 'presentation'" />
        <Button
          v-if="ready"
          variant="subtle"
          :disabled="!ready"
          @click="present"
        >
          Present
        </Button>
        <Button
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
        title="OpenPresent presentation"
        :sandbox="sandbox"
        :src="frameSrc"
        allow="fullscreen"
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
            This presentation could not be opened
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

import { useOfficeEngine } from '@/utils/officeEngine'
import EngineAiButton from '@/components/EngineAiButton.vue'
import EngineShareButton from '@/components/EngineShareButton.vue'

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

const sandbox = 'allow-scripts allow-same-origin allow-modals'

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
  command,
} = useOfficeEngine(
  {
    id: props.id,
    engineRoot: '/assets/suite/unified/pptx',
    framePage: 'editor.html',
    saveEndpoint: 'suite.drive.api.unified.save_pptx',
    formats: ['pptx', 'pptm'],
    mime: 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    label: 'PPTX',
    noun: 'presentation',
  },
  frameEl,
)

/** The editor's own slide show: full screen, its keys, its presenter view. */
function present() {
  void command('slideshow.from-beginning')
}

/** Browser print, for the slide as it is laid out in the engine frame. */
function printDeck() {
  window.print()
}

onMounted(() => {
  mount()
  void open()
})

onBeforeUnmount(unmount)
</script>
