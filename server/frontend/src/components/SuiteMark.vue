<!-- Home Office compact mark for tight logo slots.
     Frappe UI's SidebarHeader renders the logo inside a 28px square box with
     overflow-hidden, so the full SuiteLogo lockup would be clipped to a sliver.
     The coloured house-and-arrow icon sits on its own transparent background
     here, so it reads the same in light and dark mode without a navy tile;
     the sidebar's title carries the wordmark. Use SuiteLogo in wide positions
     (launcher, app headers). -->
<template>
  <span class="inline-flex size-full items-center justify-center">
    <img
      :src="logo"
      alt="Home Office"
      class="size-6 object-contain"
      draggable="false"
    />
  </span>
</template>

<script setup lang="ts">
import logo from '@/assets/brand/home-office-icon.svg'
</script>
