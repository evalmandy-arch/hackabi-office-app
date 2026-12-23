<template>
  <div class="flex h-full w-full flex-col items-center justify-center gap-3 p-6 text-center">
    <FileText class="h-10 w-10 text-ink-gray-5" />
    <div class="text-base-medium text-ink-gray-9">{{ props.previewEntity?.file_name }}</div>
    <div class="text-sm text-ink-gray-6">PDFs open in the Suite PDF app, powered by pdfcraft.</div>
    <Button variant="solid" label="Open in PDF" @click="open" />
  </div>
</template>

<script setup lang="ts">
import { Button } from 'frappe-ui'
import FileText from '~icons/lucide/file-text'

import { openPdfTools } from '@/utils/pdfEngine'

const props = defineProps<{ previewEntity?: { name: string; file_name: string } }>()

function open() {
  if (props.previewEntity?.name) openPdfTools(props.previewEntity.name)
}
</script>
