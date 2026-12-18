<!--
  The one loading screen for every Suite editor (Writer, Present, Sheets).

  This is Present's loading UI: plain centred text on the surface colour. The
  background is opaque, unlike the old `bg-surface-white/80`, because the
  engine frames paint their own chrome before the document is ready — Writer
  used to show a full ribbon and "Starting Writer..." behind a translucent
  veil. One component keeps every editor identical and hides that boot page.
-->
<template>
  <Transition name="suite-editor-fade">
    <div
      v-if="loading"
      class="absolute inset-0 z-30 grid place-items-center bg-surface-white text-sm text-ink-gray-6"
    >
      {{ label }}
    </div>
  </Transition>
</template>

<style scoped>
/* A release reaches an engine at different times on different devices. Fade
   the veil out instead of yanking it, so no engine boot page flashes through. */
.suite-editor-fade-enter-active,
.suite-editor-fade-leave-active {
  transition: opacity 180ms ease;
}
.suite-editor-fade-enter-from,
.suite-editor-fade-leave-to {
  opacity: 0;
}
</style>

<script setup lang="ts">
withDefaults(
  defineProps<{ loading: boolean; label?: string }>(),
  { label: 'Starting the editor…' },
)
</script>
