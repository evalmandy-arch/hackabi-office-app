<!-- Home Office in-app logo: the white Home Office lockup on a navy bar, so it
     stays readable in light and dark mode everywhere, including the phone.
     Used in every app's logo position (Writer, Sheets, Slides, Drive, Mail,
     Calendar, Meet, Forms, Converter) instead of the old per-app marks. -->
<template>
  <span
    class="inline-flex items-center rounded-md bg-[#001F54] px-2 py-1 text-white"
    :class="className"
  >
    <img
      :src="logo"
      alt="Home Office"
      class="w-auto"
      draggable="false"
      :style="{ height: `${height}px` }"
    />
  </span>
</template>

<script setup lang="ts">
import logo from '@/assets/brand/logo-lockup-dark.png'

withDefaults(
  defineProps<{ height?: number; className?: string }>(),
  { height: 24, className: '' },
)
</script>
