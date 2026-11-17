<template>
  <!-- Office files preview inside the app: each format the Suite owns an engine
       for is mounted here, same origin and same file, so an edit made in this
       pane saves to the document the reader opened. Formats without an engine
       are offered as a download, which is honest rather than a pane that never
       loads. -->
  <iframe
    v-if="editorUrl"
    :key="previewEntity.name"
    :src="editorUrl"
    class="absolute inset-0 h-full w-full border-0 bg-surface-base"
    allow="clipboard-read; clipboard-write"
  ></iframe>

  <div
    v-else
    class="h-full w-full overflow-auto flex items-center justify-center p-6"
  >
    <div
      class="w-full max-w-[440px] bg-surface-base rounded-4 shadow-xl p-8 flex flex-col items-center gap-5 text-center"
    >
      <div class="text-xl-semibold text-ink-gray-9 break-words w-full">
        {{ fileName }}
      </div>

      <p class="text-p-base text-ink-gray-7">{{ reason }}</p>

      <Button class="w-full" variant="outline" @click="download">
        Download
      </Button>
    </div>
  </div>
</template>
<script setup>
// Preview for Office files in Drive.
//
// Upstream renders these in Microsoft's Office Online viewer, which fetches the
// file from this server. That cannot work for a private Drive file: Microsoft's
// servers are not logged in, so the iframe only ever returned "An error
// occurred".
//
// Every format the Suite owns an engine for is mounted here instead: OpenDoc
// for Word documents, OpenCalc for spreadsheets, OpenPresent for presentations.
// The engine page runs on this same origin (same session, same file), so a save
// rewrites the file the reader opened. Anything left over is offered as a
// download.
import { Button } from 'frappe-ui'
import { computed } from 'vue'

const props = defineProps({
  previewEntity: Object,
})

const fileName = computed(() => props.previewEntity?.file_name || 'File')

const extension = computed(() => {
  const name = String(props.previewEntity?.file_name || '').toLowerCase()
  const dot = name.lastIndexOf('.')
  return dot < 0 ? '' : name.slice(dot + 1)
})

/**
 * The engine that owns this format, as a route on this app.
 *
 * These are the three owned engines, and nothing else: a file with no engine
 * here has no editor in the Suite, so it gets the download card below rather
 * than a link to a page that would fail.
 */
const editorUrl = computed(() => {
  const id = props.previewEntity?.name
  if (!id) return ''
  const encoded = encodeURIComponent(id)
  switch (extension.value) {
    case 'docx':
    case 'docm':
      return `/writer/docx/${encoded}`
    case 'xlsx':
    case 'xlsm':
      return `/sheets/xlsx/${encoded}`
    case 'pptx':
    case 'pptm':
      return `/slides/pptx/${encoded}`
    default:
      return ''
  }
})

const reason = computed(() => {
  if (extension.value === 'doc') {
    return 'Older Word files (.doc) cannot be edited here. Download it, save it as .docx, then upload it again.'
  }
  return 'This file type has no editor in the Suite yet. Download it to open it in another app.'
})

// Same URL FileRender's own Download button uses, so it works from the session
// cookie and needs no token round-trip.
const download = () => {
  window.location.href =
    '/api/method/suite.drive.api.files.get_file_content?entity_name=' +
    encodeURIComponent(props.previewEntity.name) +
    '&trigger_download=1'
}
</script>
