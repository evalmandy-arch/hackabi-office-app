<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { UmoEditor } from '@umoteam/editor'
import '@umoteam/editor/style'
import { useRoute } from 'vue-router'
import { frappeApi } from '../api/frappe'
const route = useRoute()
const id = computed(() => String(route.params.id || ''))
const title = ref('Untitled document')
const loading = ref(false)
const message = ref('')
const documentContent = ref('')
const editorOptions = computed(() => ({
  document: { title: title.value, content: documentContent.value },
  onSave: async (content: unknown, page: unknown, document: unknown) => {
    if (!id.value) { message.value = 'Create a workspace document before saving.'; return false }
    try {
      const html = typeof content === 'string' ? content : (content as { html?: string } | null)?.html || ''
      await frappeApi.saveDocument(id.value, JSON.stringify({ content, page, document }), html)
      message.value = 'Saved'; return true
    } catch (e) { message.value = e instanceof Error ? e.message : 'Save failed'; return false }
  }
}))
onMounted(async () => {
  if (!id.value) return
  loading.value = true
  try { const d = await frappeApi.getDocument(id.value); title.value = d.title; documentContent.value = d.content_html || '' }
  catch (e) { message.value = e instanceof Error ? e.message : 'Unable to open document' }
  finally { loading.value = false }
})
</script>
<template>
  <section class="editor-page"><div class="editor-heading"><div><p class="eyebrow">WRITER</p><h1>{{ title }}</h1><p class="muted">Umo rich-content editor integration candidate.</p></div><span class="save-state">{{ message || (loading ? 'Loading…' : 'Draft') }}</span></div>
    <div class="editor-frame"><UmoEditor v-bind="editorOptions" /></div>
    <p class="compat-note">Important: Umo content JSON is not a guarantee of full-fidelity DOCX import/export. The canonical DOCX engine must be selected separately after Casual Docs / OpenDoc / GenOffice round-trip testing.</p>
  </section>
</template>
