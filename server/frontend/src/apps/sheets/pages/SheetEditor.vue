<template>
  <SheetEditor :id="id" @close="goHome" @saved="onSaved" />
  <Dialogs />
</template>

<script setup>
import { Dialogs } from 'frappe-ui'
import { useRouter } from 'vue-router'

import SheetEditor from '@/apps/sheets/components/SheetEditor/index.vue'
import { setupTheme } from '@/utils/setupTheme'

setupTheme()

defineProps({
  // The sheet name (route param). 'new' is the special create id.
  id: { type: String, default: 'new' },
})

const router = useRouter()

function goHome() {
  router.push({ name: 'sheets-home' })
}

// After a brand-new sheet is persisted the editor emits the server-assigned
// name; swap the URL (replace, not push) from /sheets/new to /sheets/<name>
// so a reload / share-link points at the real doc — mirrors the old
// history.replaceState(`?id=${name}`).
function onSaved(name) {
  if (!name) return
  router.replace({ name: 'sheets-editor', params: { id: name } })
}
</script>

