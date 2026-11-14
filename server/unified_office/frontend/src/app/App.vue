<script setup lang="ts">
import { FrappeUIProvider } from 'frappe-ui'
import { onMounted, ref } from 'vue'
import { RouterLink, RouterView } from 'vue-router'
import { frappeApi } from '../api/frappe'
const user = ref('Workspace')
const error = ref('')
onMounted(async () => {
  try { const info = await frappeApi.bootstrap(); user.value = info.full_name || info.user }
  catch (e) { error.value = e instanceof Error ? e.message : 'Unable to connect to Frappe' }
})
const nav = [
  { to: '/', label: 'Home', icon: '⌂' }, { to: '/writer', label: 'Writer', icon: '▤' },
  { to: '/sheets', label: 'Sheets', icon: '▦' }, { to: '/canvas', label: 'Canvas', icon: '▧' },
  { to: '/sign', label: 'Sign', icon: '✍' }
]
</script>
<template>
  <FrappeUIProvider>
  <div class="office-shell">
    <aside class="sidebar">
      <RouterLink to="/" class="brand"><span class="brand-mark">U</span><span>Unified Office</span></RouterLink>
      <div class="workspace-label">WORKSPACE</div>
      <nav><RouterLink v-for="item in nav" :key="item.to" :to="item.to" class="nav-item"><span>{{ item.icon }}</span>{{ item.label }}</RouterLink></nav>
      <div class="sidebar-bottom"><div class="avatar">{{ user.slice(0,1).toUpperCase() }}</div><div class="user-label"><strong>{{ user }}</strong><small>Connected workspace</small></div></div>
    </aside>
    <main class="main-area"><header class="topbar"><div class="breadcrumbs">Workspace <span>/</span> Unified Office</div><div class="top-actions"><span class="connection-dot"></span><span>Connected</span></div></header><div v-if="error" class="notice">{{ error }}. Open this page from an authenticated Frappe session.</div><RouterView /></main>
  </div>
  </FrappeUIProvider>
</template>
