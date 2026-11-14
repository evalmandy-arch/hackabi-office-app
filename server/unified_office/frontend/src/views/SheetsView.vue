<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Button } from 'frappe-ui'
import { createUniver, LocaleType, mergeLocales } from '@univerjs/presets'
import { UniverSheetsCorePreset } from '@univerjs/preset-sheets-core'
import UniverPresetSheetsCoreEnUS from '@univerjs/preset-sheets-core/locales/en-US'
import '@univerjs/preset-sheets-core/lib/index.css'
import { frappeApi } from '../api/frappe'
const route = useRoute()
const router = useRouter()
const documentId = computed(() => String(route.params.id || ''))
const notice = ref('')
const saving = ref(false)
const creating = ref(false)
let univerInstance: ReturnType<typeof createUniver>['univer'] | null = null
let univerAPI: ReturnType<typeof createUniver>['univerAPI'] | null = null
async function createWorkbookRecord() {
  creating.value = true
  try { const doc = await frappeApi.createDocument('Untitled workbook', 'sheet'); await router.replace(`/sheets/${doc.name}`) }
  catch (e) { notice.value = e instanceof Error ? e.message : 'Could not create workbook record' }
  finally { creating.value = false }
}
async function saveWorkbook() {
  if (!documentId.value || !univerAPI) { notice.value = 'Create a workspace record before saving.'; return }
  saving.value = true
  try {
    const workbook = univerAPI.getActiveWorkbook()
    if (!workbook) throw new Error('No active workbook')
    await frappeApi.saveDocument(documentId.value, JSON.stringify(workbook.save()))
    notice.value = 'Workbook snapshot saved to the Frappe editor record.'
  } catch (e) { notice.value = e instanceof Error ? e.message : 'Save failed' }
  finally { saving.value = false }
}
onMounted(async () => {
  try {
    let snapshot: Record<string, unknown> = {}
    if (documentId.value) {
      const doc = await frappeApi.getDocument(documentId.value)
      if (doc.content_json) snapshot = JSON.parse(doc.content_json)
    }
    const runtime = createUniver({
      locale: LocaleType.EN_US,
      locales: { [LocaleType.EN_US]: mergeLocales(UniverPresetSheetsCoreEnUS) },
      presets: [UniverSheetsCorePreset({ container: 'unified-office-sheet-editor' })]
    })
    univerInstance = runtime.univer
    univerAPI = runtime.univerAPI
    univerAPI.createWorkbook(snapshot)
  } catch (e) { notice.value = e instanceof Error ? e.message : 'Univer initialization failed' }
})
onBeforeUnmount(() => { univerInstance?.dispose(); univerInstance = null; univerAPI = null })
</script>
<template><section class="editor-page"><div class="editor-heading"><div><p class="eyebrow">SHEETS</p><h1>Spreadsheet workspace</h1><p class="muted">Univer OSS Sheets SDK integration candidate.</p></div><div class="top-actions"><Button v-if="!documentId" variant="solid" :loading="creating" @click="createWorkbookRecord">New workbook</Button><Button v-else variant="solid" icon-left="lucide-save" :loading="saving" @click="saveWorkbook">Save</Button></div></div><p v-if="notice" class="notice">{{ notice }}</p><div id="unified-office-sheet-editor" class="univer-container"></div><p class="compat-note">This saves a Univer JSON snapshot to the starter DocType. It is not XLSX import/export. Connect a separately validated OpenCalc/GenOffice file-format adapter before claiming Office workbook compatibility.</p></section></template>
