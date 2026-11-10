<template>
  <!-- Everything people sent back. Public answers and in-app answers sit in the
       same list, newest first, and the whole lot exports to a spreadsheet. -->
  <div class="flex h-full min-h-0 flex-col bg-surface-base">
    <header class="border-b border-outline-gray-1 px-2 py-2">
      <div class="mx-auto flex w-full max-w-3xl items-center gap-2">
        <button
          class="flex size-9 shrink-0 items-center justify-center rounded-3 text-ink-gray-7 hover:bg-surface-gray-2"
          aria-label="Back to forms"
          @click="goBack"
        >
          <ArrowLeft class="size-5" />
        </button>
        <div class="min-w-0 flex-1">
          <h1 class="truncate text-lg-semibold text-ink-gray-9">
            {{ title || 'Responses' }}
          </h1>
          <p class="truncate text-p-sm text-ink-gray-5">
            {{ responses.length }} response{{ responses.length === 1 ? '' : 's' }}
            <template v-if="publicCount"> · {{ publicCount }} from the public link</template>
          </p>
        </div>
        <button
          v-if="responses.length"
          class="flex size-9 shrink-0 items-center justify-center rounded-3 text-ink-gray-6 hover:bg-surface-gray-2"
          aria-label="Download these responses as a spreadsheet"
          @click="exportCsv"
        >
          <Download class="size-4" />
        </button>
        <button
          class="flex size-9 shrink-0 items-center justify-center rounded-3 text-ink-gray-6 hover:bg-surface-gray-2"
          aria-label="Refresh"
          @click="load"
        >
          <RefreshCw class="size-4" />
        </button>
      </div>
    </header>

    <div class="mx-auto min-h-0 w-full max-w-3xl flex-1 overflow-y-auto">
      <div
        v-if="loading"
        class="flex items-center justify-center gap-2 py-16 text-p-base text-ink-gray-5"
      >
        <Spinner class="size-4" />
        Loading responses…
      </div>

      <div v-else-if="error" class="px-6 py-16 text-center">
        <p class="text-p-base text-ink-gray-6">{{ error }}</p>
      </div>

      <div v-else-if="!responses.length" class="px-6 py-16 text-center">
        <Inbox class="mx-auto mb-3 size-8 text-ink-gray-4" />
        <p class="text-p-base text-ink-gray-6">No answers yet.</p>
        <Button
          v-if="publicUrl"
          class="mt-4"
          variant="outline"
          :icon-left="Link2"
          label="Copy the public link"
          @click="copyLink"
        />
      </div>

      <ul v-else class="divide-y divide-outline-gray-1">
        <li v-for="row in responses" :key="row.name" class="px-4 py-3">
          <div class="flex items-start justify-between gap-3">
            <div class="min-w-0">
              <p class="truncate text-p-base font-medium text-ink-gray-9">
                {{ whoOf(row) }}
              </p>
              <p class="text-p-sm text-ink-gray-5">
                {{ whenOf(row.creation) }} ·
                <span :class="row.source === 'Public link' ? 'text-ink-green-7' : ''">
                  {{ row.source || 'In the app' }}
                </span>
              </p>
            </div>
            <div class="flex shrink-0 items-center gap-1">
              <a
                v-if="row.pdf_file"
                :href="row.pdf_file"
                target="_blank"
                rel="noopener"
                class="flex size-8 items-center justify-center rounded-2 text-ink-gray-5 hover:bg-surface-gray-2"
                aria-label="Open the PDF of this answer"
              >
                <FileText class="size-4" />
              </a>
              <button
                class="flex size-8 items-center justify-center rounded-2 text-ink-gray-5 hover:bg-surface-gray-2"
                :aria-label="expanded === row.name ? 'Hide the answers' : 'Show the answers'"
                @click="toggle(row.name)"
              >
                <ChevronDown
                  class="size-4 transition-transform"
                  :class="expanded === row.name ? 'rotate-180' : ''"
                />
              </button>
            </div>
          </div>

          <dl v-if="expanded === row.name" class="mt-3 space-y-2">
            <div v-for="field in questionFields" :key="field.key">
              <dt class="text-p-sm text-ink-gray-5">{{ field.label }}</dt>
              <dd class="text-p-base text-ink-gray-8">
                <a
                  v-if="isLink(row.answers[field.key])"
                  :href="row.answers[field.key]"
                  target="_blank"
                  rel="noopener"
                  class="break-all underline"
                >
                  {{ fileName(row.answers[field.key]) }}
                </a>
                <template v-else>{{ answerText(row.answers[field.key]) }}</template>
              </dd>
            </div>
          </dl>
        </li>
      </ul>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Button, Spinner, toast, usePageMeta } from 'frappe-ui'
import {
  ArrowLeft,
  ChevronDown,
  Download,
  FileText,
  Inbox,
  Link2,
  RefreshCw,
} from 'lucide-vue-next'

import { appPageMeta } from '@/utils/documentTitle'
import { callOffline } from '@/utils/offline'

const route = useRoute()
const router = useRouter()

const loading = ref(true)
const error = ref('')
const responses = ref([])
const fields = ref([])
const title = ref('')
const publicUrl = ref('')
const expanded = ref('')

const formName = computed(() => String(route.params.formName || ''))
const questionFields = computed(() =>
  fields.value.filter((field) => !['heading', 'paragraph', 'image'].includes(field.type)),
)
const publicCount = computed(
  () => responses.value.filter((row) => row.source === 'Public link').length,
)

usePageMeta(() => appPageMeta(title.value || 'Responses', 'Forms'))

function messageOf(err, fallback) {
  return err?.messages?.[0] || err?.message || fallback
}

function goBack() {
  router.push({ name: 'forms-home' })
}

function whoOf(row) {
  return row.submitter_name || row.submitted_by_name || 'Anonymous'
}

function whenOf(value) {
  if (!value) return ''
  const date = new Date(String(value).replace(' ', 'T'))
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString(undefined, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function isLink(value) {
  return typeof value === 'string' && value.startsWith('/')
}

function fileName(value) {
  return String(value).split('/').pop()
}

function answerText(value) {
  if (Array.isArray(value)) return value.join(', ')
  if (value === true) return 'Yes'
  if (value === false) return 'No'
  return String(value ?? '')
}

function toggle(name) {
  expanded.value = expanded.value === name ? '' : name
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [form, list] = await Promise.all([
      callOffline('suite.suite_core.api.office_forms.get_form', { name: formName.value }),
      callOffline('suite.suite_core.api.office_forms.list_submissions', {
        form: formName.value,
      }),
    ])
    fields.value = form.data?.fields || []
    title.value = form.data?.title || ''
    publicUrl.value = form.data?.public_url || ''
    responses.value = Array.isArray(list.data) ? list.data : []
  } catch (err) {
    error.value = messageOf(err, 'Could not load the responses.')
  } finally {
    loading.value = false
  }
}

function csvCell(value) {
  const text = answerText(value).replace(/"/g, '""')
  return `"${text}"`
}

function exportCsv() {
  const header = ['When', 'Who', 'Email', 'Source', ...questionFields.value.map((f) => f.label)]
  const lines = [header.map(csvCell).join(',')]
  for (const row of responses.value) {
    lines.push(
      [
        csvCell(whenOf(row.creation)),
        csvCell(row.submitter_name || row.submitted_by_name || ''),
        csvCell(row.submitter_email || ''),
        csvCell(row.source || ''),
        ...questionFields.value.map((field) => csvCell(row.answers[field.key])),
      ].join(','),
    )
  }
  const blob = new Blob(['\ufeff' + lines.join('\r\n')], {
    type: 'text/csv;charset=utf-8',
  })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `${(title.value || 'form').replace(/[^\w\d -]/g, '')} responses.csv`
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
  toast.success('Spreadsheet downloaded.')
}

async function copyLink() {
  try {
    await navigator.clipboard.writeText(publicUrl.value)
    toast.success('Public link copied.')
  } catch {
    window.prompt('Copy this link:', publicUrl.value)
  }
}

onMounted(load)
</script>
