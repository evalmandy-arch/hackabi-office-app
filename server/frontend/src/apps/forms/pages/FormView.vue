<template>
  <!-- Fill in a form you built. The questions come from the saved design, so
       this screen never invents anything; answers are stored as an Office Form
       Submission and a copy of the filled form is filed as a PDF. -->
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
            {{ form?.title || 'Form' }}
          </h1>
          <p class="truncate text-p-sm text-ink-gray-5">
            <template v-if="form">
              {{ form.submissions }} response{{ form.submissions === 1 ? '' : 's' }}
              <template v-if="form.is_public"> · shared publicly</template>
            </template>
            <template v-else>Loading…</template>
          </p>
        </div>
        <button
          v-if="form?.public_url"
          class="flex size-9 shrink-0 items-center justify-center rounded-3 text-ink-gray-6 hover:bg-surface-gray-2"
          aria-label="Copy the public link"
          @click="copyLink"
        >
          <Link2 class="size-4" />
        </button>
        <button
          v-if="form?.can_edit && form.submissions"
          class="flex size-9 shrink-0 items-center justify-center rounded-3 text-ink-gray-6 hover:bg-surface-gray-2"
          aria-label="See the answers"
          @click="openResponses"
        >
          <Inbox class="size-4" />
        </button>
        <button
          v-if="form?.can_edit && !saved"
          class="flex size-9 shrink-0 items-center justify-center rounded-3 text-ink-gray-6 hover:bg-surface-gray-2"
          aria-label="Edit this form"
          @click="editForm"
        >
          <Pencil class="size-4" />
        </button>
      </div>
    </header>

    <div
      v-if="offline"
      class="flex items-center gap-2 border-b border-outline-amber-1 bg-surface-amber-1 px-4 py-2 text-p-sm text-ink-amber-7"
    >
      <CloudOff class="size-4 shrink-0" />
      Offline — answers, and any file, are kept on this device and sent when the
      connection returns.
    </div>

    <div class="mx-auto min-h-0 w-full max-w-3xl flex-1 overflow-y-auto">
      <div
        v-if="loading"
        class="flex items-center justify-center gap-2 py-16 text-p-base text-ink-gray-5"
      >
        <Spinner class="size-4" />
        Loading the form…
      </div>

      <div v-else-if="error" class="px-6 py-16 text-center">
        <p class="text-p-base text-ink-gray-6">{{ error }}</p>
      </div>

      <!-- Saved -->
      <div v-else-if="saved" class="px-6 py-16 text-center">
        <CheckCircle2
          class="mx-auto mb-3 size-10"
          :class="queued ? 'text-ink-amber-7' : 'text-ink-green-7'"
        />
        <p class="text-lg-semibold text-ink-gray-9">
          {{ queued ? 'Saved on this device' : 'Submitted' }}
        </p>
        <p class="mt-2 text-p-base text-ink-gray-6">{{ savedMessage }}</p>
        <div class="mt-6 flex flex-col gap-2">
          <Button variant="solid" label="Fill in another" @click="startOver" />
          <Button variant="subtle" label="Back to forms" @click="goBack" />
        </div>
      </div>

      <form v-else class="space-y-5 px-4 py-4" @submit.prevent="submit">
        <img
          v-if="form?.cover_image && !coverFailed"
          :src="form.cover_image"
          alt=""
          class="h-32 w-full rounded-4 object-cover"
          @error="coverFailed = true"
        />
        <p v-if="form?.description" class="whitespace-pre-line text-p-base text-ink-gray-6">
          {{ form.description }}
        </p>

        <p v-if="pageCount > 1" class="text-p-sm text-ink-gray-5">
          Page {{ pageIndex + 1 }} of {{ pageCount }}
        </p>

        <FormFields
          :fields="currentPageFields"
          :values="values"
          :attachments="attachments"
          :theme-color="form?.theme_color || '#001F54'"
          @pick-file="pickFile"
          @clear-file="clearFile"
        />

        <p v-if="submitError" class="rounded-3 bg-surface-red-1 px-3 py-2 text-p-sm text-ink-red-6">
          {{ submitError }}
        </p>

        <div v-if="pageCount > 1" class="flex gap-2">
          <Button
            v-if="pageIndex > 0"
            variant="outline"
            class="flex-1"
            label="Back"
            @click="prevPage"
          />
          <Button
            v-if="!isLastPage"
            variant="solid"
            class="flex-1"
            label="Continue"
            :style="{ backgroundColor: form?.theme_color || '#001F54', borderColor: form?.theme_color || '#001F54' }"
            @click="nextPage"
          />
        </div>

        <Button
          v-if="isLastPage"
          class="w-full"
          variant="solid"
          type="submit"
          :loading="submitting"
          label="Submit"
        />
      </form>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Button, Spinner, toast, usePageMeta } from 'frappe-ui'
import {
  ArrowLeft,
  CheckCircle2,
  CloudOff,
  Inbox,
  Link2,
  Pencil,
} from 'lucide-vue-next'

import { appPageMeta } from '@/utils/documentTitle'
import { callOffline, isNetworkError, isOffline, sendOrQueue } from '@/utils/offline'
import FormFields from '@/apps/forms/components/FormFields.vue'
import { formPages, missingOnPage } from '@/apps/forms/utils/formPages.js'

const route = useRoute()
const router = useRouter()

const form = ref(null)
const loading = ref(true)
const error = ref('')
const offline = ref(false)
const values = reactive({})
const attachments = reactive({})
const submitting = ref(false)
const submitError = ref('')
const saved = ref(false)
const queued = ref(false)
const savedMessage = ref('')

const coverFailed = ref(false)

const formName = computed(() => String(route.params.formName || ''))
const fields = computed(() => form.value?.fields || [])
const pageIndex = ref(0)
const pages = computed(() => formPages(fields.value))
const pageCount = computed(() => pages.value.length)
const currentPageFields = computed(() => pages.value[pageIndex.value] || [])
const isLastPage = computed(() => pageIndex.value >= pageCount.value - 1)

function prevPage() {
  if (pageIndex.value > 0) pageIndex.value -= 1
  submitError.value = ''
}

function nextPage() {
  const missing = missingOnPage(currentPageFields.value, values, attachments)
  if (missing.length) {
    submitError.value = `Please answer: ${missing.join(', ')}.`
    return
  }
  submitError.value = ''
  if (!isLastPage.value) pageIndex.value += 1
}

usePageMeta(() => appPageMeta(form.value?.title || 'Form', 'Forms'))

function messageOf(err, fallback) {
  return err?.messages?.[0] || err?.message || fallback
}

function goBack() {
  router.push({ name: 'forms-home' })
}

function openResponses() {
  router.push({ name: 'forms-responses', params: { formName: formName.value } })
}

function editForm() {
  router.push({ name: 'forms-builder-edit', params: { formName: formName.value } })
}

function resetValues() {
  for (const key of Object.keys(values)) delete values[key]
  for (const key of Object.keys(attachments)) delete attachments[key]
  for (const field of fields.value) {
    if (field.type === 'checkboxes') values[field.key] = []
    else if (field.type === 'checkbox') values[field.key] = false
    else values[field.key] = ''
  }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const result = await callOffline('suite.suite_core.api.office_forms.get_form', {
      name: formName.value,
    })
    form.value = result.data
    offline.value = result.offline
    coverFailed.value = false
    resetValues()
  } catch (err) {
    offline.value = !!err?.offline
    error.value = messageOf(err, 'Could not open this form.')
  } finally {
    loading.value = false
  }
}

function pickFile(field, file) {
  attachments[field.key] = {
    blob: file,
    name: file.name,
    mime: file.type || '',
    modified: file.lastModified || 0,
  }
  values[field.key] = ''
}

function clearFile(field) {
  delete attachments[field.key]
}

function isBlank(value) {
  if (value === true) return false
  if (Array.isArray(value)) return value.length === 0
  return !String(value ?? '').trim()
}

async function submit() {
  if (submitting.value || !form.value) return
  submitError.value = ''

  const missing = []
  for (const field of fields.value) {
    if (!field.required) continue
    if (field.type === 'file') {
      if (!attachments[field.key] && isBlank(values[field.key])) missing.push(field.label)
      continue
    }
    if (isBlank(values[field.key])) missing.push(field.label)
  }
  if (missing.length) {
    submitError.value = `Please answer: ${missing.join(', ')}.`
    return
  }

  const uploads = Object.entries(attachments).map(([field, item]) => ({
    field,
    blob: item.blob,
    name: item.name,
    mime: item.mime,
    modified: item.modified,
  }))

  submitting.value = true
  try {
    const result = await sendOrQueue(
      'suite.suite_core.api.office_forms.submit_form',
      {
        form: formName.value,
        data: JSON.stringify({ ...values }),
      },
      { label: form.value.title, uploads },
    )

    if (result.queued) {
      queued.value = true
      savedMessage.value =
        'Your answer, and any file, will be sent as soon as the connection is back.'
    } else {
      queued.value = false
      savedMessage.value =
        result.data?.message || 'Thank you — your answer has been saved.'
    }
    saved.value = true
  } catch (err) {
    if (isNetworkError(err) && !isOffline()) {
      submitError.value = 'The connection dropped. Try again.'
    } else {
      submitError.value = messageOf(err, 'Could not send that form.')
    }
  } finally {
    submitting.value = false
  }
}

async function copyLink() {
  try {
    await navigator.clipboard.writeText(form.value.public_url)
    toast.success('Public link copied.')
  } catch {
    window.prompt('Copy this link:', form.value.public_url)
  }
}

function startOver() {
  resetValues()
  pageIndex.value = 0
  submitError.value = ''
  saved.value = false
  queued.value = false
  savedMessage.value = ''
}

watch(
  () => route.params.formName,
  (next) => {
    if (next && next !== form.value?.name) {
      saved.value = false
      load()
    }
  },
)

onMounted(load)
</script>
