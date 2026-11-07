<template>
  <!-- A public form: what someone sees when they open a shared link. No account
       and no app chrome — just the form, its pictures and a Submit button. -->
  <div
    class="min-h-screen w-full"
    :style="pageStyle"
  >
    <div class="mx-auto w-full max-w-2xl px-3 py-4 sm:py-8">
      <div
        v-if="loading"
        class="flex items-center justify-center gap-2 py-24 text-p-base text-ink-gray-5"
      >
        <Spinner class="size-4" />
        Loading…
      </div>

      <div
        v-else-if="error"
        class="rounded-4 border border-outline-gray-2 bg-surface-base p-6 text-center shadow-sm"
      >
        <p class="text-lg-semibold text-ink-gray-9">This form is not available</p>
        <p class="mt-2 text-p-base text-ink-gray-6">{{ error }}</p>
      </div>

      <div
        v-else-if="sent"
        class="overflow-hidden rounded-4 border border-outline-gray-2 bg-surface-base shadow-sm"
      >
        <div class="h-2 w-full" :style="{ backgroundColor: themeColor }"></div>
        <div class="px-6 py-12 text-center">
          <CheckCircle2 class="mx-auto mb-3 size-10 text-ink-green-7" />
          <p class="text-lg-semibold text-ink-gray-9">Submitted</p>
          <p class="mt-2 text-p-base text-ink-gray-6">{{ confirmation }}</p>
          <button
            class="mt-6 rounded-3 px-4 py-2 text-p-sm font-medium text-white"
            :style="{ backgroundColor: themeColor }"
            @click="again"
          >
            Send another answer
          </button>
        </div>
      </div>

      <form v-else class="space-y-3" @submit.prevent="submit">
        <!-- Header card: cover picture, logo, title -->
        <div class="overflow-hidden rounded-4 border border-outline-gray-2 bg-surface-base shadow-sm">
          <img
            v-if="form.cover_image"
            :src="form.cover_image"
            alt=""
            class="h-40 w-full object-cover sm:h-52"
          />
          <div v-else class="h-2 w-full" :style="{ backgroundColor: themeColor }"></div>

          <div class="px-4 py-5 sm:px-6">
            <img
              v-if="form.logo_image"
              :src="form.logo_image"
              alt=""
              class="mb-3 max-h-14 max-w-[160px] object-contain"
            />
            <h1 class="text-xl-semibold text-ink-gray-9">{{ form.title }}</h1>
            <p v-if="form.description" class="mt-2 whitespace-pre-line text-p-base text-ink-gray-6">
              {{ form.description }}
            </p>
            <p v-if="form.welcome_message" class="mt-2 whitespace-pre-line text-p-sm text-ink-gray-5">
              {{ form.welcome_message }}
            </p>
            <p class="mt-3 text-p-sm text-ink-gray-4">
              <span class="text-ink-red-6">*</span> Required
            </p>
          </div>
        </div>

        <!-- The questions, one page at a time -->
        <div class="rounded-4 border border-outline-gray-2 bg-surface-base px-4 py-5 shadow-sm sm:px-6">
          <p v-if="pageCount > 1" class="mb-4 text-p-sm text-ink-gray-5">
            Page {{ pageIndex + 1 }} of {{ pageCount }}
          </p>
          <FormFields
            :fields="currentPageFields"
            :values="values"
            :attachments="attachments"
            :theme-color="themeColor"
            @pick-file="pickFile"
            @clear-file="clearFile"
          />
        </div>

        <div
          v-if="pageCount > 1"
          class="flex items-center justify-between gap-2 pt-1"
        >
          <button
            v-if="pageIndex > 0"
            type="button"
            class="rounded-3 border border-outline-gray-2 bg-surface-base px-4 py-2 text-p-sm text-ink-gray-7"
            @click="prevPage"
          >
            Back
          </button>
          <span v-else></span>
          <button
            v-if="!isLastPage"
            type="button"
            class="rounded-3 px-4 py-2 text-p-sm font-medium text-white"
            :style="{ backgroundColor: themeColor }"
            @click="nextPage"
          >
            Continue
          </button>
        </div>

        <!-- Who is answering (optional) -->
        <div
          v-if="form.collect_name || form.collect_email"
          class="space-y-3 rounded-4 border border-outline-gray-2 bg-surface-base px-4 py-5 shadow-sm sm:px-6"
        >
          <div v-if="form.collect_name">
            <label class="block text-p-sm font-medium text-ink-gray-8">Your name</label>
            <input
              v-model="who.name"
              type="text"
              maxlength="140"
              class="mt-1 w-full rounded-3 border border-outline-gray-2 bg-surface-base px-3 py-2 text-p-base text-ink-gray-9"
            />
          </div>
          <div v-if="form.collect_email">
            <label class="block text-p-sm font-medium text-ink-gray-8">Your email</label>
            <input
              v-model="who.email"
              type="email"
              maxlength="140"
              class="mt-1 w-full rounded-3 border border-outline-gray-2 bg-surface-base px-3 py-2 text-p-base text-ink-gray-9"
            />
          </div>
        </div>

        <!-- Spam trap: people never see this, bots fill it in -->
        <input
          v-model="trap"
          type="text"
          tabindex="-1"
          autocomplete="off"
          aria-hidden="true"
          class="hidden"
        />

        <p v-if="submitError" class="rounded-3 bg-surface-red-1 px-3 py-2 text-p-sm text-ink-red-6">
          {{ submitError }}
        </p>

        <div class="pb-8 pt-1">
          <button
            type="submit"
            class="w-full rounded-3 px-6 py-3 text-p-base font-medium text-white disabled:opacity-60 sm:w-auto"
            :style="{ backgroundColor: themeColor }"
            :disabled="submitting"
          >
            {{ submitting ? 'Sending…' : 'Submit' }}
          </button>
        </div>
      </form>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { Spinner, call, usePageMeta } from 'frappe-ui'
import { CheckCircle2 } from 'lucide-vue-next'

import { appPageMeta } from '@/utils/documentTitle'
import FormFields from '@/apps/forms/components/FormFields.vue'
import { formPages, missingOnPage } from '@/apps/forms/utils/formPages.js'

const route = useRoute()

const form = ref(null)
const loading = ref(true)
const error = ref('')
const submitting = ref(false)
const submitError = ref('')
const sent = ref(false)
const confirmation = ref('')
const trap = ref('')
const values = reactive({})
const attachments = reactive({})
const who = reactive({ name: '', email: '' })

const slug = computed(() => String(route.params.slug || ''))
const themeColor = computed(() => form.value?.theme_color || '#2563eb')
const questionFields = computed(() => form.value?.fields || [])
const pageIndex = ref(0)
const pages = computed(() => formPages(questionFields.value))
const pageCount = computed(() => pages.value.length)
const currentPageFields = computed(() => pages.value[pageIndex.value] || [])
const isLastPage = computed(() => pageIndex.value >= pageCount.value - 1)
const confirmationText = computed(
  () =>
    form.value?.confirmation_message ||
    'Thank you — your answer has been saved.',
)

usePageMeta(() => appPageMeta(form.value?.title || 'Form', 'Form'))

const pageStyle = computed(() => {
  const background = form.value?.background_color || '#f6f7fb'
  const image = form.value?.background_image
  if (image) {
    return {
      backgroundColor: background,
      backgroundImage: `linear-gradient(rgba(255,255,255,0.86), rgba(255,255,255,0.86)), url("${image}")`,
      backgroundSize: 'cover',
      backgroundPosition: 'center',
      backgroundAttachment: 'fixed',
    }
  }
  return { backgroundColor: background }
})

function messageOf(err, fallback) {
  return err?.messages?.[0] || err?.message || fallback
}

function resetValues() {
  for (const key of Object.keys(values)) delete values[key]
  for (const key of Object.keys(attachments)) delete attachments[key]
  for (const field of questionFields.value) {
    if (field.type === 'checkboxes') values[field.key] = []
    else if (field.type === 'checkbox') values[field.key] = false
    else values[field.key] = ''
  }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    form.value = await call('suite.suite_core.api.office_forms.public_form', {
      slug: slug.value,
    })
    confirmation.value = form.value.confirmation_message || confirmationText.value
    resetValues()
    pageIndex.value = 0
  } catch (err) {
    error.value = messageOf(
      err,
      'The link may be wrong, or the form is no longer shared.',
    )
  } finally {
    loading.value = false
  }
}

function pickFile(field, file) {
  attachments[field.key] = {
    blob: file,
    name: file.name,
    mime: file.type || '',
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

async function uploadFor(key, item) {
  const body = new FormData()
  body.append('file', item.blob, item.name)
  const query = `slug=${encodeURIComponent(slug.value)}&field=${encodeURIComponent(key)}`
  const response = await fetch(
    `/api/method/suite.suite_core.api.office_forms.public_upload?${query}`,
    { method: 'POST', credentials: 'include', body },
  )
  if (!response.ok) throw new Error('The upload did not reach the server.')
  const payload = await response.json()
  return payload?.message?.file_url || payload?.file_url || ''
}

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

async function submit() {
  if (submitting.value || !form.value) return
  submitError.value = ''

  const missing = []
  for (const field of questionFields.value) {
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

  submitting.value = true
  try {
    const answers = { ...values }
    for (const [key, item] of Object.entries(attachments)) {
      answers[key] = await uploadFor(key, item)
    }

    const result = await call('suite.suite_core.api.office_forms.public_submit', {
      slug: slug.value,
      data: JSON.stringify(answers),
      email: who.email || '',
      name: who.name || '',
      website: trap.value || '',
    })
    confirmation.value = result?.message || confirmationText.value
    sent.value = true
  } catch (err) {
    submitError.value = messageOf(err, 'Could not send your answer. Try again.')
  } finally {
    submitting.value = false
  }
}

function again() {
  resetValues()
  pageIndex.value = 0
  who.name = ''
  who.email = ''
  submitError.value = ''
  sent.value = false
}

onMounted(load)
</script>
