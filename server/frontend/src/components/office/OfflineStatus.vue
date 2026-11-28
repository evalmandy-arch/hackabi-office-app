<template>
  <div
    v-if="notice || queued"
    class="pointer-events-auto absolute bottom-4 left-4 z-10 flex max-w-sm items-center gap-2 rounded border border-outline-gray-2 bg-surface-white px-3 py-2 text-sm text-ink-gray-7 shadow-md"
  >
    <span class="min-w-0 flex-1">{{ notice || `${queued} edit(s) waiting to sync.` }}</span>
    <Button v-if="queued && !conflict" variant="outline" @click="emit('sync')">Sync now</Button>
  </div>
</template>

<script setup lang="ts">
import { Button } from 'frappe-ui'

defineProps<{ notice: string; queued: number; conflict: boolean }>()
const emit = defineEmits<{ sync: [] }>()
</script>
