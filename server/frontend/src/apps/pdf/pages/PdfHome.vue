<template>
  <div class="flex min-h-full flex-col bg-surface-gray-1">
    <header class="border-b border-outline-gray-1 bg-surface-base">
      <div class="mx-auto flex max-w-6xl flex-wrap items-center gap-3 px-4 py-3 sm:px-6">
        <SuiteLogo :height="22" />
        <div class="h-5 w-px bg-outline-gray-2"></div>
        <div class="min-w-0 flex-1">
          <h1 class="truncate text-lg-semibold text-ink-gray-9">PDF</h1>
          <p class="truncate text-p-sm text-ink-gray-5">
            One engine for every PDF job — organize, edit, privacy and conversion.
          </p>
        </div>
        <Button href="/drive" variant="outline" :icon-left="FolderOpen" label="Open Drive" />
      </div>
    </header>

    <main class="mx-auto w-full max-w-6xl flex-1 px-4 py-5 sm:px-6 sm:py-7">
      <div v-if="catalog.loading" class="py-16 text-center text-p-sm text-ink-gray-5">
        Loading tools…
      </div>
      <div v-else-if="catalog.error" class="rounded-6 border border-outline-red-2 bg-surface-red-1 p-4 text-sm text-ink-red-7">
        {{ catalog.error }}
      </div>
      <div v-else class="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <section class="min-w-0 space-y-4">
          <div class="flex flex-wrap gap-2">
            <button
              v-for="family in families"
              :key="family.id"
              type="button"
              class="rounded-6 px-3 py-1.5 text-p-sm transition"
              :class="activeFamily === family.id
                ? 'bg-surface-gray-9 text-ink-white'
                : 'bg-surface-base text-ink-gray-7 hover:bg-surface-gray-2'"
              @click="selectFamily(family.id)"
            >
              {{ family.label }}
            </button>
          </div>

          <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            <button
              v-for="tool in visibleTools"
              :key="tool.id"
              type="button"
              class="rounded-8 border bg-surface-base p-4 text-left transition"
              :class="selectedId === tool.id
                ? 'border-[#00AEEF] ring-1 ring-[#00AEEF]'
                : 'border-outline-gray-2 hover:border-[#4682B4]'"
              @click="selectTool(tool)"
            >
              <span class="block text-p-base font-medium text-ink-gray-9">{{ tool.label }}</span>
              <span class="mt-1 block text-p-sm text-ink-gray-5">
                {{ tool.inputs === 'many' ? 'Multiple files' : tool.inputs === 'none' ? 'No file needed' : 'One file' }}
              </span>
            </button>
          </div>
        </section>

        <aside class="min-w-0 rounded-8 border border-outline-gray-2 bg-surface-base p-4">
          <template v-if="currentTool">
            <h2 class="text-base-semibold text-ink-gray-9">{{ currentTool.label }}</h2>
            <p class="mt-1 text-p-sm text-ink-gray-5">Choose from Drive</p>

            <div v-if="inputNeeded" class="mt-3 max-h-56 space-y-2 overflow-auto rounded-6 border border-outline-gray-2 p-2">
              <label
                v-for="row in files"
                :key="row.name"
                class="flex cursor-pointer items-center gap-2 rounded-4 px-2 py-1.5 text-p-sm text-ink-gray-8 hover:bg-surface-gray-1"
              >
                <input
                  v-model="selectedFiles"
                  type="checkbox"
                  :value="row.name"
                  class="accent-[#001F54]"
                />
                <span class="min-w-0 flex-1 truncate">{{ row.file_name }}</span>
              </label>
              <p v-if="!files.length" class="p-2 text-p-sm text-ink-gray-5">No files of this type in Drive.</p>
            </div>

            <div class="mt-4 space-y-3">
              <label v-for="f in currentTool.fields" :key="f.name" class="block">
                <span class="mb-1 block text-p-sm text-ink-gray-6">{{ f.label }}</span>
                <select
                  v-if="f.type === 'select'"
                  v-model="options[f.name]"
                  class="w-full rounded-6 border border-outline-gray-2 bg-surface-base px-2 py-1.5 text-p-sm"
                >
                  <option v-for="o in f.options" :key="o" :value="o">{{ o }}</option>
                </select>
                <textarea
                  v-else-if="f.type === 'textarea'"
                  v-model="options[f.name]"
                  rows="3"
                  class="w-full rounded-6 border border-outline-gray-2 bg-surface-base px-2 py-1.5 text-p-sm"
                />
                <input
                  v-else
                  v-model="options[f.name]"
                  :type="f.type === 'password' ? 'password' : f.type === 'number' ? 'number' : 'text'"
                  class="w-full rounded-6 border border-outline-gray-2 bg-surface-base px-2 py-1.5 text-p-sm"
                />
              </label>
            </div>

            <Button
              class="mt-4 w-full"
              variant="solid"
              :loading="running"
              :disabled="running || (inputNeeded && !selectedFiles.length)"
              label="Run tool"
              @click="runTool"
            />

            <div v-if="result" class="mt-4 rounded-6 border border-outline-green-2 bg-surface-green-1 p-3 text-p-sm text-ink-green-7">
              <p>Done — {{ result.file_name }}</p>
              <a :href="result.url" class="mt-1 block underline" target="_blank" rel="noopener">Open result</a>
            </div>
            <p v-if="error" class="mt-3 text-p-sm text-ink-red-6">{{ error }}</p>
          </template>
          <p v-else class="text-p-sm text-ink-gray-5">Choose a tool to get started.</p>
        </aside>
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
import { Button, createResource, toast } from 'frappe-ui'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import SuiteLogo from '@/components/SuiteLogo.vue'
import { listPdfFiles, runPdfTool } from '@/utils/pdfEngine'

const route = useRoute()

type Field = { name: string; label: string; type: string; default: unknown; options: string[] }
type Tool = {
  id: string
  label: string
  family: string
  inputs: 'one' | 'many' | 'none'
  fields: Field[]
  chained: boolean
}

const catalog = createResource({
  url: 'suite.suite_core.api.pdf.get_catalog',
  auto: true,
  transform: (data: { families: { id: string; label: string }[]; tools: Tool[] }) => data,
})

const families = computed(() => catalog.data?.families || [])
const tools = computed<Tool[]>(() => catalog.data?.tools || [])
const activeFamily = ref('organize')
const selectedId = ref('')
const files = ref<{ name: string; file_name: string }[]>([])
const selectedFiles = ref<string[]>([])
const options = reactive<Record<string, unknown>>({})
const running = ref(false)
const result = ref<{ name: string; file_name: string; url: string } | null>(null)
const error = ref('')

const visibleTools = computed(() => tools.value.filter((t) => t.family === activeFamily.value))
const currentTool = computed(() => tools.value.find((t) => t.id === selectedId.value) || null)
const inputNeeded = computed(() => currentTool.value?.inputs !== 'none')

function kindFor(tool: Tool): string {
  if (tool.id.includes('word') || tool.id === 'office-to-pdf' || tool.id === 'pdf-to-word') return 'word'
  if (tool.id.includes('excel') || tool.id === 'pdf-to-excel') return 'cell'
  if (tool.id.includes('pptx') || tool.id === 'pdf-to-pptx') return 'slide'
  return 'pdf'
}

function selectFamily(id: string) {
  activeFamily.value = id
  selectedId.value = ''
  selectedFiles.value = []
  result.value = null
  error.value = ''
}

function selectTool(tool: Tool) {
  selectedId.value = tool.id
  selectedFiles.value = []
  result.value = null
  error.value = ''
  Object.keys(options).forEach((key) => delete options[key])
  tool.fields.forEach((f) => {
    options[f.name] = f.default
  })
  void loadFiles()
}

async function loadFiles() {
  if (!currentTool.value || !inputNeeded.value) {
    files.value = []
    return
  }
  try {
    files.value = await listPdfFiles(kindFor(currentTool.value), 100)
  } catch {
    files.value = []
  }
  const fromLink = String(route.query.file || '')
  if (fromLink && files.value.some((row) => row.name === fromLink)) {
    selectedFiles.value = [fromLink]
  }
}

async function runTool() {
  if (!currentTool.value) return
  running.value = true
  error.value = ''
  result.value = null
  try {
    result.value = await runPdfTool(currentTool.value.id, selectedFiles.value, { ...options })
    toast.success('Done — result saved to Drive.')
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'The tool could not run.'
  } finally {
    running.value = false
  }
}

onMounted(() => {
  watch(
    () => catalog.data,
    () => {
      if (!selectedId.value && visibleTools.value.length) selectTool(visibleTools.value[0])
    },
    { immediate: true },
  )
})
</script>
