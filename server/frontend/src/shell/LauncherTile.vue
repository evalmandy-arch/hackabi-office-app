<template>
  <button
    type="button"
    class="flex flex-col items-center text-center focus:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
  >
    <div class="flex size-[54px] items-center justify-center">
      <img
        :src="logo"
        :alt="label"
        class="size-[54px] object-contain"
        draggable="false"
      />
    </div>
    <div class="mt-3 text-sm-medium leading-none text-ink-gray-9">{{ label }}</div>
  </button>
</template>

<script setup lang="ts">
defineProps<{
  logo: string
  label: string
}>()
</script>
