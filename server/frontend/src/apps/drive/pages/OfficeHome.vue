<template>
  <!-- The Writer / Sheets / Slides home screens all render this.
       It is a plain list of the real files in Drive, of the kind that app
       edits, so one Drive is the source of truth. Opening a row goes to the
       Suite's own editor (/office), which reads that file and saves back over
       it: no copy, no second library, no login prompt. -->
  <div class="flex h-full min-h-0 flex-col bg-surface-gray-1">
    <header class="shrink-0 border-b border-outline-gray-1 bg-surface-base">
      <div
        class="mx-auto flex w-full max-w-5xl flex-wrap items-center gap-2 px-4 py-3 sm:px-6"
      >
        <SuiteLogo :height="24" />
        <div class="min-w-0 flex-1">
          <h1 class="truncate text-lg-semibold text-ink-gray-9">{{ title }}</h1>
          <p class="truncate text-p-sm text-ink-gray-5">{{ summary }}</p>
        </div>
        <Button
          v-if="createKind"
          variant="solid"
          :icon-left="Plus"
          :loading="creating"
          label="New"
          @click="createNew"
        />
        <Button
          variant="subtle"
          :icon-left="UploadIcon"
          :loading="uploading"
          label="Upload"
          @click="chooseFile"
        />
        <input
          ref="picker"
          type="file"
          class="hidden"
          :accept="accept"
          @change="uploadPicked"
        />
      </div>
    </header>

    <div class="min-h-0 flex-1 overflow-y-auto">
      <div class="mx-auto w-full max-w-5xl px-4 py-6 sm:px-6 sm:py-8">
        <div
          v-if="files.loading && !rows.length"
          class="flex items-center justify-center gap-2 py-16 text-p-base text-ink-gray-5"
        >
          <Spinner class="size-4" />
          Loading files…
        </div>

        <div
          v-else-if="files.error"
          class="rounded-4 border border-outline-gray-1 bg-surface-base px-6 py-16 text-center shadow-sm"
        >
          <p class="text-p-base text-ink-gray-6">{{ errorText }}</p>
          <Button
            class="mt-3"
            variant="outline"
            :icon-left="Refresh"
            label="Try again"
            @click="files.fetch()"
          />
        </div>

        <div
          v-else-if="!rows.length"
          class="rounded-4 border border-outline-gray-1 bg-surface-base px-6 py-16 text-center shadow-sm"
        >
          <component :is="kindIcon" class="mx-auto mb-3 size-8 text-ink-gray-4" />
          <p class="text-p-base text-ink-gray-6">No {{ noun }} files yet.</p>
          <p class="mt-1 text-p-sm text-ink-gray-5">
            Create one, or upload a file you already have.
          </p>
        </div>

        <ul
          v-else
          class="divide-y divide-outline-gray-1 overflow-hidden rounded-4 border border-outline-gray-1 bg-surface-base shadow-sm"
        >
          <li
            v-for="row in rows"
            :key="row.name"
            class="flex items-center"
          >
            <button
              class="flex min-w-0 flex-1 items-center gap-3 px-4 py-3 text-left hover:bg-surface-gray-2 active:bg-surface-gray-3"
              @click="open(row)"
            >
              <component
                :is="kindIcon"
                class="size-5 shrink-0 text-ink-gray-5"
              />
              <span class="min-w-0 flex-1">
                <span class="block truncate text-p-base text-ink-gray-8">
                  {{ row.file_name }}
                </span>
                <span class="block text-p-sm text-ink-gray-5">
                  {{ sizeText(row.file_size) }} · {{ dateText(row.modified) }}
                  <template v-if="isPdf(row)"> · PDF editor</template>
                </span>
              </span>
            </button>
            <button
              v-if="engine(row)"
              type="button"
              class="mr-2 shrink-0 rounded-3 border border-outline-gray-2 px-2 py-1 text-p-sm text-ink-gray-7 hover:bg-surface-gray-2 disabled:opacity-60"
              :disabled="isOffline()"
              :title="engine(row).hint"
              @click="openInEngine(row)"
            >
              {{ engine(row).label }}
            </button>
            <button
              v-if="!isPdf(row)"
              type="button"
              class="mr-2 shrink-0 rounded-3 border border-outline-gray-2 px-2 py-1 text-p-sm text-ink-gray-7 hover:bg-surface-gray-2 disabled:opacity-60"
              :disabled="converting === row.name"
              @click="convertToPdf(row)"
            >
              {{ converting === row.name ? 'Converting…' : 'Convert to PDF' }}
            </button>
          </li>
        </ul>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  Button,
  Spinner,
  call,
  createResource,
  toast,
  useFileUpload,
  usePageMeta,
} from 'frappe-ui'
import {
  FileText,
  Plus,
  Presentation,
  RefreshCw,
  Table,
  Upload as UploadIcon,
} from 'lucide-vue-next'

import { appPageMeta } from '@/utils/documentTitle'
import SuiteLogo from '@/components/SuiteLogo.vue'
import { isOffline, queueUpload, PENDING_LABEL } from '@/utils/offline'

const props = defineProps({
  kind: { type: String, default: 'word' },
  title: { type: String, default: 'Files' },
})

const router = useRouter()

// One entry per app. `create` is the blank file made by the "New" button;
// `accept` is what the file picker offers, matching the extensions the
// document server can actually open for that kind.
const KINDS = {
  word: {
    noun: 'document',
    icon: FileText,
    create: 'docx',
    accept: '.docx,.docm,.dotx,.dotm,.odt,.ott,.rtf,.txt,.md,.html,.epub,.doc',
  },
  cell: {
    noun: 'spreadsheet',
    icon: Table,
    create: 'xlsx',
    accept: '.xlsx,.xlsm,.xlsb,.xltx,.xltm,.xls,.ods,.ots,.csv,.tsv',
  },
  slide: {
    noun: 'presentation',
    icon: Presentation,
    create: 'pptx',
    accept: '.pptx,.pptm,.ppsx,.ppsm,.potx,.potm,.odp,.otp,.ppt,.pps',
  },
  pdf: {
    noun: 'PDF',
    icon: FileText,
    create: null,
    accept: '.pdf',
  },
}

const kind = computed(() => KINDS[props.kind] || KINDS.word)
const createKind = computed(() => kind.value.create)
const noun = computed(() => kind.value.noun)
const kindIcon = computed(() => kind.value.icon)
const accept = computed(() => kind.value.accept)

const files = createResource({
  url: 'suite.drive.api.office.list_files',
  method: 'GET',
  params: { kind: props.kind, limit: 200 },
  auto: true,
})

const rows = computed(() => (Array.isArray(files.data) ? files.data : []))

const summary = computed(() => {
  const count = rows.value.length
  if (files.loading && !count) return 'Loading…'
  if (!count) return `No ${noun.value} files yet`
  return `${count} ${noun.value}${count === 1 ? '' : 's'} in your Drive`
})

const errorText = computed(
  () =>
    files.error?.messages?.[0] ||
    files.error?.message ||
    'Could not load your files.',
)

usePageMeta(() => appPageMeta(props.title, props.title))

const creating = ref(false)
const uploading = ref(false)
const converting = ref('')
const picker = ref(null)
const uploader = useFileUpload()

function isPdf(row) {
  return String(row?.file_name || '').toLowerCase().endsWith('.pdf')
}

// The owned engines are opt-in per file while they prove themselves against
// real documents; `/office` stays the default open action. One entry per app
// kind, and only engines that are actually deployed are offered — an engine
// that is not on the server must not put a button in front of the visitor
// (OpenDoc, the Word engine, is not deployed yet, so Writer is absent here on
// purpose). The extension decides whether the button is there at all.
const ENGINES = {
  cell: {
    endings: ['.xlsx', '.xlsm'],
    route: 'sheets-open-calc',
    label: 'Edit in OpenCalc',
    hint: 'Open with the new spreadsheet engine',
  },
  slide: {
    endings: ['.pptx', '.pptm'],
    route: 'slides-open-present',
    label: 'Edit in OpenPresent',
    hint: 'Open with the new presentation engine',
  },
}

function engine(row) {
  if (isPdf(row)) return null
  const name = String(row?.file_name || '').toLowerCase()
  const found = ENGINES[props.kind]
  return found && found.endings.some((ending) => name.endsWith(ending)) ? found : null
}

async function openInEngine(row) {
  if (!row?.name) return
  const found = engine(row)
  if (!found) return
  if (isOffline()) {
    toast.info(PENDING_LABEL)
    return
  }
  await router.push({
    name: found.route,
    params: { id: row.name, slug: slugFor(row.file_name) },
  })
}

/** Route slug only: readable, and never able to add path segments. */
function slugFor(name) {
  return String(name || '')
    .replace(/\.[^.]+$/, '')
    .replace(/[^a-zA-Z0-9._-]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60)
}

async function convertToPdf(row) {
  if (!row?.name || converting.value) return
  if (isOffline()) {
    toast.info(PENDING_LABEL)
    return
  }
  converting.value = row.name
  try {
    const result = await call('suite.drive.api.office.convert', {
      file: row.name,
      target: 'pdf',
    })
    toast.success('Converted to PDF')
    files.fetch()
    if (result?.name) {
      window.location.assign('/office?file=' + encodeURIComponent(result.name))
    }
  } catch (error) {
    toast.error(message(error, 'Could not convert that file.'))
  } finally {
    converting.value = ''
  }
}

function message(error, fallback) {
  return error?.messages?.[0] || error?.message || fallback
}

// The editor lives at /office?file=<id>, a full page inside this same app
// scope. Assigning location keeps the phone's Back button working: it returns
// to this list.
function open(row) {
  if (!row?.name) return
  window.location.assign('/office?file=' + encodeURIComponent(row.name))
}

function go(result) {
  if (!result) return
  if (result.url) {
    window.location.assign(result.url)
  } else if (result.name) {
    open(result)
  }
}

async function createNew() {
  if (!createKind.value || creating.value) return
  if (isOffline()) {
    toast.info(PENDING_LABEL)
    return
  }
  creating.value = true
  try {
    const result = await call('suite.drive.api.office.create', {
      kind: createKind.value,
    })
    go(result)
  } catch (error) {
    toast.error(message(error, 'Could not create the file.'))
  } finally {
    creating.value = false
  }
}

function chooseFile() {
  picker.value?.click()
}

const allowed = computed(
  () =>
    new Set(
      accept.value
        .split(',')
        .map((value) => value.trim().replace(/^\./, '').toLowerCase())
        .filter(Boolean),
    ),
)

function canOpen(name) {
  const extension = String(name || '')
    .toLowerCase()
    .split('.')
    .pop()
  return allowed.value.has(extension)
}

async function uploadPicked(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return

  if (isOffline()) {
    const queued = await queueUpload(file, { label: file.name })
    toast.info(
      queued
        ? `${file.name} is ${PENDING_LABEL.toLowerCase()}.`
        : PENDING_LABEL,
    )
    return
  }

  uploading.value = true
  try {
    const uploaded = await new Promise((resolve, reject) => {
      uploader
        .upload(file, {
          private: true,
          params: {
            total_file_size: file.size,
            file_modified: file.lastModified,
          },
          upload_endpoint: '/api/method/suite.drive.api.files.upload_file',
        })
        .then(resolve)
        .catch(reject)
    })

    toast.success(`${file.name} uploaded`)
    files.fetch()

    // A file this app can open goes straight into the editor; anything else
    // stays in Drive and the toast is the whole story.
    if (uploaded?.name && canOpen(uploaded.file_name || file.name)) {
      open(uploaded)
    }
  } catch (error) {
    toast.error(message(error, 'Upload failed.'))
  } finally {
    uploading.value = false
  }
}

function sizeText(bytes) {
  const size = Number(bytes) || 0
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${Math.round(size / 1024)} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}

function dateText(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleDateString(undefined, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })
}
</script>
