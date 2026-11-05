<template>
  <!-- Any file the document server can open (Word, Excel, PowerPoint, PDF,
       Visio) opens here, in place: the file is shown in the editor and every
       save goes back over the same file. No second app, no external service,
       and no "copy (1).docx" in the folder. -->
  <iframe
    v-if="isOfficeDoc"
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
// Every format the self-hosted document server understands is now opened in the
// Suite itself: /office runs on this same origin (same session, same file), so
// the page loads here and a save rewrites the file the reader opened. Anything
// left over is offered as a download, which is honest rather than a button that
// always fails.
import { Button } from 'frappe-ui'
import { computed } from 'vue'
import { canOpenInOffice } from '@/apps/drive/utils/openInWriter'

const props = defineProps({
  previewEntity: Object,
})

const fileName = computed(() => props.previewEntity?.file_name || 'File')
const isOfficeDoc = computed(() => canOpenInOffice(props.previewEntity))

const editorUrl = computed(
  () =>
    '/office?file=' +
    encodeURIComponent(props.previewEntity?.name || '') +
    '&embed=1'
)

const reason = computed(() => {
  const name = (props.previewEntity?.file_name || '').toLowerCase()
  if (name.endsWith('.doc')) {
    return 'Older Word files (.doc) cannot be edited here. Download it, save it as .docx, then upload it again.'
  }
  return 'This file type cannot be opened inside the Suite yet. Download it to open it in another app.'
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
