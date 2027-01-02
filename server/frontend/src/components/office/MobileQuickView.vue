<template>
  <div class="absolute inset-0 z-20 flex flex-col overflow-hidden bg-surface-white">
    <header
      class="flex items-center justify-between gap-3 border-b border-outline-gray-2 px-4 py-3"
    >
      <div class="min-w-0">
        <div class="truncate text-base font-semibold text-ink-gray-9">
          {{ filename || label || 'Document' }}
        </div>
        <div class="text-xs text-ink-gray-5">Quick view · tap Edit for the full editor</div>
      </div>
      <Button variant="solid" @click="$emit('edit')">Edit</Button>
    </header>
    <div class="flex-1 overflow-y-auto px-4 py-4">
      <div v-if="loading" class="py-12 text-center text-sm text-ink-gray-6">
        Loading quick view…
      </div>
      <div v-else-if="error" class="space-y-3 py-12 text-center">
        <div class="text-sm text-ink-gray-7">{{ error }}</div>
        <Button variant="outline" @click="$emit('edit')">Open full editor</Button>
      </div>
      <template v-else>
        <article
          class="mx-auto max-w-prose whitespace-pre-wrap break-words text-sm leading-relaxed text-ink-gray-8"
        >
          {{ text || 'This document has no readable text. Open the full editor to see its layout.' }}
        </article>
        <p v-if="truncated" class="mx-auto mt-6 max-w-prose text-xs text-ink-gray-5">
          Preview truncated. Open the full editor for the complete document.
        </p>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Button, call } from 'frappe-ui'
import { onMounted, ref } from 'vue'

const props = defineProps<{ id: string; label?: string }>()
defineEmits<{ (e: 'edit'): void }>()

const filename = ref('')
const text = ref('')
const truncated = ref(false)
const loading = ref(true)
const error = ref('')

onMounted(async () => {
  try {
    const data = (await call('suite.drive.api.unified.quick_view', { file: props.id })) as {
      file_name?: string
      text?: string
      truncated?: boolean
    }
    filename.value = data?.file_name || ''
    text.value = data?.text || ''
    truncated.value = Boolean(data?.truncated)
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Could not load the quick view.'
  } finally {
    loading.value = false
  }
})
</script>
