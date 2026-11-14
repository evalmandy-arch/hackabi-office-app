<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Button } from 'frappe-ui'
import { RouterLink, useRouter } from 'vue-router'
import { frappeApi, type OfficeDocument } from '../api/frappe'
const docs = ref<OfficeDocument[]>([])
const error = ref('')
const router = useRouter()
const creating = ref(false)
async function createNew() {
  creating.value = true
  try { const d = await frappeApi.createDocument('Untitled document', 'rich'); await router.push(`/writer/${d.name}`) }
  catch (e) { error.value = e instanceof Error ? e.message : 'Unable to create document' }
  finally { creating.value = false }
}
onMounted(async () => { try { docs.value = await frappeApi.listDocuments() } catch (e) { error.value = e instanceof Error ? e.message : 'Unable to load documents' } })
const modules = [
  { title: 'Writer', detail: 'Create and edit rich documents', to: '/writer', icon: '▤' },
  { title: 'Sheets', detail: 'Work with structured data', to: '/sheets', icon: '▦' },
  { title: 'Canvas', detail: 'Maps, ideas and knowledge pages', to: '/canvas', icon: '▧' },
  { title: 'Sign & PDF', detail: 'Signing workflows and PDF tools', to: '/sign', icon: '✍' }
]
</script>
<template>
  <section class="page-wrap">
    <div class="hero"><div><p class="eyebrow">YOUR WORKSPACE</p><h1>Everything, in one place.</h1><p class="muted">Create, collaborate and manage work without leaving your workspace.</p></div><div class="hero-orb">U</div></div>
    <div class="section-head"><h2>Apps</h2><Button variant="solid" icon-left="lucide-plus" :loading="creating" @click="createNew">New document</Button></div>
    <div class="module-grid"><RouterLink v-for="m in modules" :key="m.title" :to="m.to" class="module-card"><span class="module-icon">{{ m.icon }}</span><strong>{{ m.title }}</strong><span>{{ m.detail }}</span></RouterLink></div>
    <div class="section-head"><h2>Recent documents</h2><span class="muted">Native editor records in this starter</span></div>
    <p v-if="error" class="notice">{{ error }}</p><div v-else-if="!docs.length" class="empty-state">No editor documents yet. Create one in Writer or Sheets.</div>
    <div v-else class="doc-list"><div v-for="d in docs" :key="d.name" class="doc-row"><span class="module-icon">{{ d.document_type === 'sheet' ? '▦' : '▤' }}</span><div><strong>{{ d.title }}</strong><small>{{ d.document_type }} · {{ d.name }}</small></div></div></div>
  </section>
</template>
