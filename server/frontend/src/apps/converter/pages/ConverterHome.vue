<template>
  <!-- Home Office Converter: a standalone app for turning documents into
       PDFs and Office files, combining documents, and comparing versions.
       Everything is stored in Drive, next to the source file. -->
  <div class="flex min-h-full flex-col bg-surface-gray-1">
    <header class="border-b border-outline-gray-1 bg-surface-base">
      <div class="mx-auto flex max-w-6xl flex-wrap items-center gap-3 px-4 py-3 sm:px-6">
        <SuiteLogo :height="22" />
        <div class="h-5 w-px bg-outline-gray-2"></div>
        <div class="flex min-w-0 flex-1 items-center gap-2.5">
          <img :src="converterLogo" alt="" class="size-9 shrink-0 rounded-2" />
          <div class="min-w-0">
            <h1 class="truncate text-lg-semibold text-ink-gray-9">Converter</h1>
            <p class="truncate text-p-sm text-ink-gray-5">
              PDFs, Office files, merges and comparisons — all in your Drive.
            </p>
          </div>
        </div>
        <a
          href="/drive"
          class="inline-flex items-center gap-1.5 rounded-3 border border-outline-gray-2 px-3 py-2 text-p-sm text-ink-gray-7 hover:bg-surface-gray-2"
        >
          <FolderOpen class="size-4" />
          Open Drive
        </a>
      </div>
    </header>

    <main class="mx-auto w-full max-w-6xl flex-1 px-4 py-5 sm:px-6 sm:py-7">
      <div class="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <section class="min-w-0 space-y-4">
          <!-- Mode: convert / merge / compare -->
          <div class="grid grid-cols-3 gap-1 rounded-4 border border-outline-gray-1 bg-surface-base p-1">
            <button
              v-for="option in MODES"
              :key="option.value"
              type="button"
              class="flex items-center justify-center gap-2 rounded-3 px-2 py-2.5 text-p-sm transition"
              :class="
                mode === option.value
                  ? 'bg-[#001F54] text-white shadow-sm'
                  : 'text-ink-gray-6 hover:bg-surface-gray-2'
              "
              @click="mode = option.value"
            >
              <component :is="option.icon" class="size-4 shrink-0" />
              <span class="truncate">{{ option.label }}</span>
            </button>
          </div>

          <!-- Drop zone -->
          <label
            class="flex min-h-48 cursor-pointer flex-col items-center justify-center rounded-4 border-2 border-dashed px-6 py-10 text-center transition"
            :class="
              dragging
                ? 'border-[#00AEEF] bg-[#00AEEF]/5'
                : 'border-outline-gray-2 bg-surface-base hover:border-[#4682B4] hover:bg-surface-gray-1'
            "
            @dragenter.prevent="dragging = true"
            @dragover.prevent="dragging = true"
            @dragleave.prevent="dragging = false"
            @drop.prevent="onDrop"
          >
            <span class="flex size-12 items-center justify-center rounded-full bg-[#001F54] text-white">
              <Upload class="size-5" />
            </span>
            <span class="mt-4 text-p-base font-medium text-ink-gray-8">
              {{ mode === 'convert' ? 'Drop files here, or choose them' : 'Drop documents here, or choose them' }}
            </span>
            <span class="mt-1 max-w-md text-p-sm text-ink-gray-5">
              {{ modeHint }}
            </span>
            <input
              ref="picker"
              type="file"
              class="hidden"
              multiple
              :accept="accept"
              @change="picked"
            />
          </label>

          <div class="flex flex-wrap items-center justify-between gap-2">
            <p class="text-p-sm text-ink-gray-5">
              {{ items.length }} {{ items.length === 1 ? 'file' : 'files' }} selected
            </p>
            <div class="flex items-center gap-2">
              <button
                type="button"
                class="inline-flex items-center gap-1.5 rounded-3 px-2.5 py-1.5 text-p-sm text-[#001F54] hover:bg-surface-gray-2"
                @click="openDrive"
              >
                <FolderOpen class="size-4" />
                Add from Drive
              </button>
              <button
                v-if="items.length"
                type="button"
                class="inline-flex items-center gap-1.5 rounded-3 px-2.5 py-1.5 text-p-sm text-ink-gray-5 hover:bg-surface-gray-2"
                @click="clearAll"
              >
                <Trash2 class="size-4" />
                Clear
              </button>
            </div>
          </div>

          <!-- Selected files -->
          <div v-if="items.length" class="overflow-hidden rounded-4 border border-outline-gray-1 bg-surface-base">
            <ul class="divide-y divide-outline-gray-1">
              <li v-for="item in items" :key="item.key" class="flex items-center gap-3 px-3 py-3 sm:px-4">
                <span class="flex size-9 shrink-0 items-center justify-center rounded-2 bg-surface-gray-2 text-ink-gray-6">
                  <component :is="iconFor(item)" class="size-4" />
                </span>
                <div class="min-w-0 flex-1">
                  <p class="truncate text-p-base text-ink-gray-8">{{ item.file_name }}</p>
                  <p class="flex flex-wrap items-center gap-x-2 text-p-sm text-ink-gray-5">
                    <span>{{ sizeText(item.size) }}</span>
                    <span aria-hidden="true">·</span>
                    <span :class="statusClass(item)">{{ statusLabel(item) }}</span>
                    <span v-if="item.error" class="text-ink-red-6">{{ item.error }}</span>
                  </p>
                </div>
                <button
                  v-if="item.result"
                  type="button"
                  class="inline-flex items-center gap-1 rounded-3 border border-outline-gray-2 px-2.5 py-1.5 text-p-sm text-ink-gray-7 hover:bg-surface-gray-2"
                  @click="openResult(item.result)"
                >
                  <ExternalLink class="size-3.5" />
                  Open
                </button>
                <button
                  type="button"
                  class="rounded-2 p-1.5 text-ink-gray-4 hover:bg-surface-gray-2 hover:text-ink-gray-7 disabled:opacity-40"
                  :disabled="busy"
                  :aria-label="`Remove ${item.file_name}`"
                  @click="removeItem(item)"
                >
                  <X class="size-4" />
                </button>
              </li>
            </ul>
          </div>

          <p v-if="mode === 'compare'" class="rounded-3 bg-[#FFBF00]/15 px-3 py-2 text-p-sm text-ink-gray-7">
            Choose exactly two documents. The result opens in the editor with tracked changes.
          </p>
          <p v-else-if="mode === 'merge'" class="rounded-3 bg-[#4682B4]/10 px-3 py-2 text-p-sm text-ink-gray-7">
            Choose two or more documents. They are combined in the order shown.
          </p>
        </section>

        <!-- Output card -->
        <aside class="space-y-4">
          <div class="rounded-4 border border-outline-gray-1 bg-surface-base p-4">
            <h2 class="text-md-semibold text-ink-gray-9">Output</h2>
            <p class="mt-1 text-p-sm text-ink-gray-5">
              {{ mode === 'merge' ? 'One combined file' : mode === 'compare' ? 'A tracked-changes copy' : 'One result per file' }}
            </p>

            <!-- Output: one picker per file kind, so a mixed batch still
                 offers Excel for the spreadsheets and Word for the documents
                 instead of collapsing to a single format. -->
            <div v-if="mode === 'convert'" class="mt-4 space-y-4">
              <div v-for="group in convertGroups" :key="group.kind">
                <div class="mb-1.5 flex items-center gap-1.5">
                  <component :is="group.icon" class="size-3.5 text-[#4682B4]" />
                  <span class="text-p-sm font-medium text-ink-gray-8">{{ group.label }}</span>
                  <span class="text-p-xs text-ink-gray-5">
                    {{ group.count === 1 ? '1 file' : `${group.count} files` }}
                  </span>
                </div>
                <div class="grid grid-cols-2 gap-2">
                  <button
                    v-for="option in group.targets"
                    :key="option.value"
                    type="button"
                    class="flex items-start gap-2 rounded-3 border px-2.5 py-2.5 text-left transition"
                    :class="
                      targetByKind[group.kind] === option.value
                        ? 'border-[#001F54] bg-[#001F54]/5 ring-1 ring-[#001F54]'
                        : 'border-outline-gray-2 hover:bg-surface-gray-1'
                    "
                    :disabled="busy"
                    @click="targetByKind[group.kind] = option.value"
                  >
                    <component :is="option.icon" class="mt-0.5 size-4 shrink-0 text-[#4682B4]" />
                    <span class="min-w-0">
                      <span class="block text-p-sm font-medium text-ink-gray-8">{{ option.label }}</span>
                      <span class="mt-0.5 block text-p-xs leading-snug text-ink-gray-5">{{ option.hint }}</span>
                    </span>
                  </button>
                </div>
              </div>
            </div>

            <div v-else-if="mode === 'merge'" class="mt-4 grid grid-cols-2 gap-2">
              <button
                v-for="option in mergeTargets"
                :key="option.value"
                type="button"
                class="flex items-start gap-2 rounded-3 border px-2.5 py-2.5 text-left transition"
                :class="
                  mergeTarget === option.value
                    ? 'border-[#001F54] bg-[#001F54]/5 ring-1 ring-[#001F54]'
                    : 'border-outline-gray-2 hover:bg-surface-gray-1'
                "
                :disabled="busy"
                @click="mergeTarget = option.value"
              >
                <component :is="option.icon" class="mt-0.5 size-4 shrink-0 text-[#4682B4]" />
                <span class="min-w-0">
                  <span class="block text-p-sm font-medium text-ink-gray-8">{{ option.label }}</span>
                  <span class="mt-0.5 block text-p-xs leading-snug text-ink-gray-5">{{ option.hint }}</span>
                </span>
              </button>
            </div>

            <p v-else class="mt-3 rounded-3 bg-surface-gray-1 px-3 py-2 text-p-sm text-ink-gray-6">
              One Word document with tracked changes, opened in the editor.
            </p>

            <Button
              class="mt-4 w-full"
              variant="solid"
              :loading="busy"
              :disabled="!items.length || busy"
              :label="actionLabel"
              @click="run"
            />
            <p class="mt-2 flex items-start gap-1.5 text-p-xs text-ink-gray-5">
              <ShieldCheck class="mt-0.5 size-3.5 shrink-0 text-[#4682B4]" />
              Files are uploaded to your Drive, then converted on this server. Nothing is sent to a third party.
            </p>
          </div>

          <div class="rounded-4 border border-outline-gray-1 bg-surface-base p-4">
            <h2 class="flex items-center gap-1.5 text-md-semibold text-ink-gray-9">
              <Sparkles class="size-4 text-[#FFBF00]" />
              What you can do
            </h2>
            <ul class="mt-3 space-y-2.5 text-p-sm text-ink-gray-6">
              <li class="flex gap-2">
                <Check class="mt-0.5 size-3.5 shrink-0 text-[#00AEEF]" />
                Convert Word, Excel, PowerPoint, OpenDocument, text and PDF files.
              </li>
              <li class="flex gap-2">
                <Check class="mt-0.5 size-3.5 shrink-0 text-[#00AEEF]" />
                Documents become PDF, Word, HTML, rich text or pictures; spreadsheets become Excel, CSV, ODS, PDF or pictures — each kind gets its own options above.
              </li>
              <li class="flex gap-2">
                <Check class="mt-0.5 size-3.5 shrink-0 text-[#00AEEF]" />
                Batch-convert several files (even mixed) in one go.
              </li>
              <li class="flex gap-2">
                <Check class="mt-0.5 size-3.5 shrink-0 text-[#00AEEF]" />
                Merge documents, or compare two versions with tracked changes.
              </li>
              <li class="flex gap-2">
                <Check class="mt-0.5 size-3.5 shrink-0 text-[#00AEEF]" />
                Open PDFs in the branded PDF editor, or edit the result in Writer.
              </li>
            </ul>
          </div>
        </aside>
      </div>

      <!-- Results -->
      <section v-if="results.length" class="mt-6">
        <div class="mb-2 flex items-center justify-between gap-2">
          <h2 class="text-md-semibold text-ink-gray-9">Finished</h2>
          <button
            type="button"
            class="text-p-sm text-ink-gray-5 hover:text-ink-gray-8"
            @click="results = []"
          >
            Clear
          </button>
        </div>
        <div class="grid gap-2 sm:grid-cols-2">
          <div
            v-for="entry in results"
            :key="entry.key"
            class="flex items-center gap-3 rounded-4 border border-outline-gray-1 bg-surface-base px-3 py-3"
          >
            <span class="flex size-9 shrink-0 items-center justify-center rounded-full bg-[#00AEEF]/10 text-[#00AEEF]">
              <Check class="size-4" />
            </span>
            <div class="min-w-0 flex-1">
              <p class="truncate text-p-base text-ink-gray-8">{{ entry.result.file_name }}</p>
              <p class="truncate text-p-sm text-ink-gray-5">{{ entry.label }}</p>
            </div>
            <button
              type="button"
              class="rounded-2 p-1.5 text-ink-gray-5 hover:bg-surface-gray-2 hover:text-ink-gray-8"
              aria-label="Open result"
              @click="openResult(entry.result)"
            >
              <ExternalLink class="size-4" />
            </button>
            <button
              type="button"
              class="rounded-2 p-1.5 text-ink-gray-5 hover:bg-surface-gray-2 hover:text-ink-gray-8"
              aria-label="Download result"
              @click="download(entry.result)"
            >
              <Download class="size-4" />
            </button>
          </div>
        </div>
      </section>
    </main>

    <!-- Add from Drive -->
    <div
      v-if="pickerOpen"
      class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-label="Add files from Drive"
      @click.self="pickerOpen = false"
    >
      <div class="flex max-h-[85vh] w-full max-w-xl flex-col overflow-hidden rounded-t-4 bg-surface-base shadow-xl sm:rounded-4">
        <div class="flex items-center justify-between border-b border-outline-gray-1 px-4 py-3">
          <h2 class="text-md-semibold text-ink-gray-9">Add from Drive</h2>
          <button
            type="button"
            class="rounded-2 p-1.5 text-ink-gray-5 hover:bg-surface-gray-2"
            aria-label="Close"
            @click="pickerOpen = false"
          >
            <X class="size-4" />
          </button>
        </div>
        <div class="flex gap-1 overflow-x-auto border-b border-outline-gray-1 px-3 py-2">
          <button
            v-for="kind in DRIVE_KINDS"
            :key="kind.value"
            type="button"
            class="shrink-0 rounded-3 px-3 py-1.5 text-p-sm"
            :class="
              pickerKind === kind.value
                ? 'bg-[#001F54] text-white'
                : 'text-ink-gray-6 hover:bg-surface-gray-2'
            "
            @click="pickerKind = kind.value"
          >
            {{ kind.label }}
          </button>
        </div>
        <div class="min-h-40 flex-1 overflow-y-auto p-2">
          <div v-if="pickerLoading" class="flex items-center justify-center gap-2 py-12 text-p-sm text-ink-gray-5">
            <Spinner class="size-4" />
            Loading files.
          </div>
          <p v-else-if="!pickerFiles.length" class="px-3 py-12 text-center text-p-sm text-ink-gray-5">
            No {{ DRIVE_KINDS.find((kind) => kind.value === pickerKind)?.label.toLowerCase() }} in Drive yet.
          </p>
          <template v-else>
            <button
              v-for="row in pickerFiles"
              :key="row.name"
              type="button"
              class="flex w-full items-center gap-3 rounded-3 px-3 py-2.5 text-left hover:bg-surface-gray-2"
              @click="addDriveFile(row)"
            >
              <span class="flex size-8 shrink-0 items-center justify-center rounded-2 bg-surface-gray-2 text-ink-gray-6">
                <component :is="iconFor({ file_name: row.file_name })" class="size-4" />
              </span>
              <span class="min-w-0 flex-1">
                <span class="block truncate text-p-base text-ink-gray-8">{{ row.file_name }}</span>
                <span class="block text-p-sm text-ink-gray-5">{{ sizeText(row.file_size) }}</span>
              </span>
              <Plus v-if="!isPicked(row)" class="size-4 text-ink-gray-4" />
              <Check v-else class="size-4 text-[#00AEEF]" />
            </button>
          </template>
        </div>
        <div class="flex items-center justify-between gap-2 border-t border-outline-gray-1 px-4 py-3">
          <span class="text-p-sm text-ink-gray-5">{{ items.length }} selected</span>
          <Button variant="solid" label="Done" @click="pickerOpen = false" />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { Button, Spinner, call, toast, useFileUpload, usePageMeta } from 'frappe-ui'
import {
  ArrowRight,
  Check,
  Download,
  ExternalLink,
  FileText,
  FolderOpen,
  GitCompare,
  Image as ImageIcon,
  Layers,
  Plus,
  Presentation,
  ShieldCheck,
  Sparkles,
  Table,
  Trash2,
  Upload,
  X,
} from 'lucide-vue-next'

import converterLogo from '@/assets/app-logos/converter.svg'
import SuiteLogo from '@/components/SuiteLogo.vue'
import { appPageMeta } from '@/utils/documentTitle'

usePageMeta(() => appPageMeta('Converter', 'Converter'))

const MODES = [
  { value: 'convert', label: 'Convert', icon: ArrowRight },
  { value: 'merge', label: 'Merge', icon: Layers },
  { value: 'compare', label: 'Compare', icon: GitCompare },
]

const DRIVE_KINDS = [
  { value: 'word', label: 'Documents' },
  { value: 'cell', label: 'Spreadsheets' },
  { value: 'slide', label: 'Presentations' },
  { value: 'pdf', label: 'PDFs' },
]

const TARGETS = {
  pdf: { value: 'pdf', label: 'PDF', hint: 'Share, print, sign', icon: FileText },
  docx: { value: 'docx', label: 'Word', hint: 'Editable document', icon: FileText },
  odt: { value: 'odt', label: 'OpenDocument', hint: 'Editable text', icon: FileText },
  txt: { value: 'txt', label: 'Plain text', hint: 'Just the words', icon: FileText },
  html: { value: 'html', label: 'HTML', hint: 'Web page', icon: FileText },
  rtf: { value: 'rtf', label: 'Rich text', hint: 'Formatted plain text', icon: FileText },
  xlsx: { value: 'xlsx', label: 'Excel', hint: 'Editable sheet', icon: Table },
  ods: { value: 'ods', label: 'OpenDocument', hint: 'Editable sheet', icon: Table },
  csv: { value: 'csv', label: 'CSV', hint: 'Raw rows', icon: Table },
  xls: { value: 'xls', label: 'Excel (old)', hint: 'Legacy Excel file', icon: Table },
  pptx: { value: 'pptx', label: 'PowerPoint', hint: 'Editable slides', icon: Presentation },
  odp: { value: 'odp', label: 'OpenDocument', hint: 'Editable slides', icon: Presentation },
  png: { value: 'png', label: 'PNG picture', hint: 'First page as a picture', icon: ImageIcon },
  jpg: { value: 'jpg', label: 'JPG picture', hint: 'First page as a picture', icon: ImageIcon },
}

const KIND_LABEL = {
  word: 'Documents',
  cell: 'Spreadsheets',
  slide: 'Presentations',
  pdf: 'PDF files',
}

const KIND_ICON = {
  word: FileText,
  cell: Table,
  slide: Presentation,
  pdf: FileText,
}

// Each kind converts inside its own family: a spreadsheet becomes Excel/CSV/ODS,
// a document becomes Word/ODT/text — the two never cross (a document can't
// become a spreadsheet). Every option below is converter-verified.
const TARGETS_BY_KIND = {
  word: [
    TARGETS.pdf,
    TARGETS.docx,
    TARGETS.odt,
    TARGETS.txt,
    TARGETS.html,
    TARGETS.rtf,
    TARGETS.png,
    TARGETS.jpg,
  ],
  cell: [
    TARGETS.pdf,
    TARGETS.xlsx,
    TARGETS.ods,
    TARGETS.csv,
    TARGETS.xls,
    TARGETS.png,
    TARGETS.jpg,
  ],
  slide: [TARGETS.pdf, TARGETS.pptx, TARGETS.odp],
  pdf: [TARGETS.pdf, TARGETS.docx],
}

const WORD_EXT = new Set([
  'docx', 'docm', 'dotx', 'dotm', 'odt', 'ott', 'rtf', 'txt', 'md', 'html', 'htm',
  'epub', 'fb2', 'doc', 'dot', 'fodt', 'pages', 'wps', 'wpt', 'xml', 'mht', 'mhtml',
])
const CELL_EXT = new Set(['xlsx', 'xlsm', 'xlsb', 'xltx', 'xltm', 'xls', 'ods', 'ots', 'csv', 'tsv'])
const SLIDE_EXT = new Set(['pptx', 'pptm', 'ppsx', 'ppsm', 'potx', 'potm', 'odp', 'otp', 'ppt', 'pps', 'pot', 'key'])
const PDF_EXT = new Set(['pdf', 'djvu', 'oxps', 'xps', 'ofd'])
const ACCEPTED_EXT = new Set([...WORD_EXT, ...CELL_EXT, ...SLIDE_EXT, ...PDF_EXT])

const mode = ref('convert')
// Each file kind converts with its own target, so a mixed batch still offers
// Excel for the spreadsheets in it. Defaults: PDF everywhere, Word for PDFs.
const targetByKind = ref({ word: 'pdf', cell: 'pdf', slide: 'pdf', pdf: 'docx' })
const mergeTarget = ref('pdf')
const items = ref([])
const results = ref([])
const busy = ref(false)
const dragging = ref(false)
const picker = ref(null)

const pickerOpen = ref(false)
const pickerKind = ref('word')
const pickerFiles = ref([])
const pickerLoading = ref(false)

const uploader = useFileUpload()

const accept = computed(() => [...ACCEPTED_EXT].map((ext) => `.${ext}`).join(','))

const modeHint = computed(() => {
  if (mode.value === 'merge') return 'Documents (Word, OpenDocument, RTF, text). Combine two or more into one file.'
  if (mode.value === 'compare') return 'Two versions of a document. The result opens with tracked changes.'
  return 'Word, Excel, PowerPoint, OpenDocument, RTF, text and PDF files — up to 50 MB each.'
})

const actionLabel = computed(() => {
  if (busy.value) return 'Working…'
  if (mode.value === 'merge') return 'Merge into one file'
  if (mode.value === 'compare') return 'Compare documents'
  return items.value.length > 1 ? `Convert ${items.value.length} files` : 'Convert file'
})

function extOf(name) {
  return String(name || '').toLowerCase().split('.').pop() || ''
}

function kindOf(name) {
  const ext = extOf(name)
  if (WORD_EXT.has(ext)) return 'word'
  if (CELL_EXT.has(ext)) return 'cell'
  if (SLIDE_EXT.has(ext)) return 'slide'
  if (PDF_EXT.has(ext)) return 'pdf'
  return 'other'
}

function iconFor(item) {
  const kind = kindOf(item.file_name)
  if (kind === 'cell') return Table
  if (kind === 'slide') return Presentation
  return FileText
}

function sizeText(bytes) {
  const size = Number(bytes) || 0
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${Math.round(size / 1024)} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}

function statusLabel(item) {
  if (item.status === 'uploading') return 'Uploading to Drive…'
  if (item.status === 'converting') return 'Converting…'
  if (item.status === 'done') return 'Done'
  if (item.status === 'error') return 'Failed'
  return item.name ? 'Ready' : 'Ready to upload'
}

function statusClass(item) {
  if (item.status === 'error') return 'text-ink-red-6'
  if (item.status === 'done') return 'text-ink-green-7'
  return ''
}

// One output picker per file kind present, so a mixed batch converts documents
// to document formats AND spreadsheets to spreadsheet formats in one run,
// instead of collapsing to PDF-only.
const convertGroups = computed(() => {
  const counts = {}
  for (const item of items.value) {
    const kind = kindOf(item.file_name)
    counts[kind] = (counts[kind] || 0) + 1
  }
  return Object.keys(TARGETS_BY_KIND)
    .filter((kind) => counts[kind])
    .map((kind) => ({
      kind,
      label: KIND_LABEL[kind],
      icon: KIND_ICON[kind],
      targets: TARGETS_BY_KIND[kind],
      count: counts[kind],
    }))
})

const mergeTargets = computed(() => [TARGETS.pdf, TARGETS.docx])

watch(mode, () => {
  results.value = []
  items.value.forEach((item) => {
    if (item.status !== 'error') {
      item.status = 'ready'
      item.error = ''
    }
    item.result = null
  })
})

function onDrop(event) {
  dragging.value = false
  addFiles(event.dataTransfer?.files)
}

function picked(event) {
  addFiles(event.target.files)
  event.target.value = ''
}

function addFiles(fileList) {
  if (busy.value) return
  const files = Array.from(fileList || [])
  for (const file of files) {
    if (!file?.name) continue
    const ext = extOf(file.name)
    if (!ACCEPTED_EXT.has(ext)) {
      toast.error(`${file.name} is not a supported file type.`)
      continue
    }
    if (mode.value !== 'convert' && !WORD_EXT.has(ext)) {
      toast.error(`${file.name}: choose a document for ${mode.value}.`)
      continue
    }
    if (items.value.some((item) => item.file_name === file.name && item.size === file.size)) continue
    items.value.push({
      key: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
      file,
      file_name: file.name,
      size: file.size,
      name: '',
      status: 'ready',
      error: '',
      result: null,
    })
  }
}

function removeItem(item) {
  if (busy.value) return
  items.value = items.value.filter((row) => row.key !== item.key)
}

function clearAll() {
  if (busy.value) return
  items.value = []
  results.value = []
}

async function uploadItem(item) {
  if (item.name) return item.name
  item.status = 'uploading'
  const uploaded = await new Promise((resolve, reject) => {
    uploader
      .upload(item.file, {
        private: true,
        params: {
          total_file_size: item.file.size,
          file_modified: item.file.lastModified,
        },
        upload_endpoint: '/api/method/suite.drive.api.files.upload_file',
      })
      .then(resolve)
      .catch(reject)
  })
  if (!uploaded?.name) throw new Error('The upload did not finish.')
  item.name = uploaded.name
  item.file_name = uploaded.file_name || item.file_name
  item.size = uploaded.file_size ?? item.size
  item.status = 'ready'
  return item.name
}

function addResult(result, label) {
  results.value.unshift({
    key: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
    result,
    label,
  })
}

function message(error, fallback = 'Something went wrong.') {
  return error?.messages?.[0] || error?.message || fallback
}

async function run() {
  if (busy.value) return
  if (!items.value.length) {
    toast.error('Add at least one file first.')
    return
  }
  if (mode.value === 'merge' && items.value.length < 2) {
    toast.error('Choose at least two documents to merge.')
    return
  }
  if (mode.value === 'compare' && items.value.length !== 2) {
    toast.error('Choose exactly two documents to compare.')
    return
  }

  busy.value = true
  try {
    if (mode.value === 'compare') {
      const [left, right] = items.value
      await uploadItem(left)
      await uploadItem(right)
      left.status = 'converting'
      right.status = 'converting'
      const result = await call('suite.drive.api.office.compare', {
        file: left.name,
        other: right.name,
      })
      left.status = 'done'
      right.status = 'done'
      addResult(result, `${left.file_name} ↔ ${right.file_name}`)
      toast.success('Comparison ready.')
      return
    }

    if (mode.value === 'merge') {
      for (const item of items.value) await uploadItem(item)
      items.value.forEach((item) => (item.status = 'converting'))
      const result = await call('suite.drive.api.office.merge', {
        files: JSON.stringify(items.value.map((item) => item.name)),
        target: mergeTarget.value,
      })
      items.value.forEach((item) => (item.status = 'done'))
      addResult(result, `${items.value.length} documents combined`)
      toast.success('Merged document ready.')
      return
    }

    let failed = 0
    for (const item of items.value) {
      const target = targetByKind.value[kindOf(item.file_name)] || 'pdf'
      try {
        await uploadItem(item)
        item.status = 'converting'
        const result = await call('suite.drive.api.office.convert', {
          file: item.name,
          target,
        })
        item.result = result
        item.status = 'done'
        addResult(result, `${item.file_name} → ${target.toUpperCase()}`)
      } catch (error) {
        failed += 1
        item.status = 'error'
        item.error = message(error, 'This file could not be converted.')
      }
    }
    if (failed) {
      toast.error(`${failed} of ${items.value.length} files could not be converted.`)
    } else {
      toast.success(items.value.length === 1 ? 'Conversion ready.' : `${items.value.length} files converted.`)
    }
  } catch (error) {
    toast.error(message(error))
  } finally {
    busy.value = false
  }
}

function openResult(result) {
  if (!result) return
  if (result.url) {
    window.location.assign(result.url)
    return
  }
  if (result.name) {
    window.location.assign(`/office?file=${encodeURIComponent(result.name)}`)
  }
}

function download(result) {
  if (!result?.name) return
  window.location.assign(
    `/api/method/suite.drive.api.files.get_file_content?entity_name=${encodeURIComponent(result.name)}&trigger_download=1`,
  )
}

function isPicked(row) {
  return items.value.some((item) => item.name === row.name)
}

function addDriveFile(row) {
  if (isPicked(row)) return
  if (mode.value !== 'convert' && !WORD_EXT.has(extOf(row.file_name))) {
    toast.error(`${row.file_name}: choose a document for ${mode.value}.`)
    return
  }
  items.value.push({
    key: row.name,
    file: null,
    file_name: row.file_name,
    size: row.file_size,
    name: row.name,
    status: 'ready',
    error: '',
    result: null,
  })
}

async function loadDrive() {
  pickerLoading.value = true
  try {
    pickerFiles.value =
      (await call('suite.drive.api.office.list_files', {
        kind: pickerKind.value,
        limit: 100,
      })) || []
  } catch (error) {
    toast.error(message(error, 'Could not load your Drive files.'))
    pickerFiles.value = []
  } finally {
    pickerLoading.value = false
  }
}

function openDrive() {
  pickerOpen.value = true
  loadDrive()
}

watch(pickerKind, loadDrive)
</script>
