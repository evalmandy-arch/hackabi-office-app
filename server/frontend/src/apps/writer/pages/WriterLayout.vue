<script setup lang="ts">
import { provide } from 'vue'
import { FrappeUIProvider } from 'frappe-ui'

import { setupTheme } from '@/utils/setupTheme'

/**
 * Writer route-group layout. The suite shell owns the chrome; OpenDoc draws
 * its own ribbon, so this layout only applies the persisted theme and renders
 * the nested route.
 */
provide('inIframe', window.self !== window.top)
setupTheme()
</script>

<template>
  <FrappeUIProvider>
    <div class="flex h-screen flex-col">
      <router-view :key="$route.fullPath" v-slot="{ Component }">
        <component :is="Component" />
      </router-view>
    </div>
  </FrappeUIProvider>
</template>
