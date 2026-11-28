<!--
  The one loading screen for every Suite editor (Writer, Present, Sheets).

  This is Present's loading UI: plain centred text on the surface colour. The
  background is opaque, unlike the old `bg-surface-white/80`, because the
  engine frames paint their own chrome before the document is ready — Writer
  used to show a full ribbon and "Starting Writer..." behind a translucent
  veil. One component keeps every editor identical and hides that boot page.
-->
<template>
  <div
    v-if="loading"
    class="absolute inset-0 grid place-items-center bg-surface-white text-sm text-ink-gray-6"
  >
    {{ label }}
  </div>
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{ loading: boolean; label?: string }>(),
  { label: 'Starting the editor…' },
)
</script>
