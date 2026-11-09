<!-- Home Office compact mark for tight logo slots.
     Frappe UI's SidebarHeader renders the logo inside a 28px square box with
     overflow-hidden, so the full SuiteLogo lockup would be clipped to a sliver.
     Here the white mark sits on the brand navy tile, which reads in both light
     and dark mode and leaves the sidebar's "Home Office" title to carry the
     wordmark. Use SuiteLogo in wide positions (launcher, app headers). -->
<template>
  <span
    class="inline-flex size-full items-center justify-center rounded-[6px] bg-[#001F54]"
  >
    <img
      :src="logo"
      alt="Home Office"
      class="size-5 object-contain"
      draggable="false"
    />
  </span>
</template>

<script setup lang="ts">
import logo from '@/assets/brand/mark-white.png'
</script>
