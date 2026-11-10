<template>
  <!-- Forms: the forms you built here, listed so you can fill them in or open
       the builder. Each form is a real record plus a fillable PDF in Drive. -->
  <div class="flex h-full min-h-0 flex-col bg-surface-gray-1">
    <header class="shrink-0 border-b border-outline-gray-1 bg-surface-base">
      <div
        class="mx-auto flex w-full max-w-5xl items-center gap-2 px-4 py-3 sm:px-6"
      >
        <SuiteLogo :height="24" />
        <div class="min-w-0 flex-1">
          <h1 class="truncate text-lg-semibold text-ink-gray-9">Forms</h1>
          <p class="truncate text-p-sm text-ink-gray-5">{{ summary }}</p>
        </div>
        <Button
          variant="solid"
          :icon-left="Plus"
          label="New form"
          @click="openBuilder()"
        />
      </div>
    </header>

    <div
      v-if="offline"
      class="flex items-center gap-2 border-b border-outline-amber-1 bg-surface-amber-1 px-4 py-2 text-p-sm text-ink-amber-7"
    >
      <CloudOff class="size-4 shrink-0" />
      Offline — showing the forms saved on this device. Answers you send are kept
      here until the connection returns.
    </div>

    <div class="min-h-0 flex-1 overflow-y-auto">
      <div class="mx-auto w-full max-w-5xl px-4 py-6 sm:px-6 sm:py-8">
        <div
          v-if="loading"
          class="flex items-center justify-center gap-2 py-16 text-p-base text-ink-gray-5"
        >
          <Spinner class="size-4" />
          Loading forms…
        </div>

        <div
          v-else-if="error"
          class="rounded-4 border border-outline-gray-1 bg-surface-base px-6 py-16 text-center shadow-sm"
        >
          <p class="text-p-base text-ink-gray-6">{{ error }}</p>
          <Button
            class="mt-3"
            variant="outline"
            :icon-left="RefreshCw"
            label="Try again"
            @click="load"
          />
        </div>

        <div
          v-else-if="!forms.length"
          class="rounded-4 border border-outline-gray-1 bg-surface-base px-6 py-16 text-center shadow-sm"
        >
          <ClipboardList class="mx-auto mb-3 size-8 text-ink-gray-4" />
          <p class="text-p-base text-ink-gray-6">No forms yet.</p>
          <p class="mt-1 text-p-sm text-ink-gray-5">
            Build one: pick the fields, and the app makes a fillable PDF for you.
          </p>
          <Button
            class="mt-4"
            variant="solid"
            :icon-left="Plus"
            label="Create a form"
            @click="openBuilder()"
          />
        </div>

        <ul
          v-else
          class="divide-y divide-outline-gray-1 overflow-hidden rounded-4 border border-outline-gray-1 bg-surface-base shadow-sm"
        >
          <li
            v-for="form in forms"
            :key="form.name"
            class="flex items-center"
          >
            <button
              class="flex min-w-0 flex-1 items-center gap-3 px-4 py-3 text-left hover:bg-surface-gray-2 active:bg-surface-gray-3"
              @click="openForm(form)"
            >
              <span
                class="flex size-10 shrink-0 items-center justify-center overflow-hidden rounded-3 bg-surface-gray-2 text-ink-gray-6"
              >
                <img
                  v-if="form.cover_image"
                  :src="form.cover_image"
                  alt=""
                  class="size-full object-cover"
                />
                <ClipboardList v-else class="size-5" />
              </span>
              <span class="min-w-0 flex-1">
                <span class="flex items-center gap-2">
                  <span class="truncate text-p-base font-medium text-ink-gray-9">
                    {{ form.title }}
                  </span>
                  <span
                    v-if="form.is_public"
                    class="shrink-0 rounded-2 bg-surface-green-1 px-1.5 py-0.5 text-[11px] text-ink-green-7"
                  >
                    Public
                  </span>
                </span>
                <span v-if="form.description" class="block truncate text-p-sm text-ink-gray-5">
                  {{ shortText(form.description, 90) }}
                </span>
                <span class="block text-p-sm text-ink-gray-5">
                  {{ form.field_count }} field{{ form.field_count === 1 ? '' : 's' }} ·
                  {{ form.submissions }} response{{ form.submissions === 1 ? '' : 's' }}
                </span>
              </span>
              <ChevronRight class="size-4 shrink-0 text-ink-gray-4" />
            </button>
            <button
              v-if="form.submissions"
              class="flex size-9 shrink-0 items-center justify-center rounded-3 text-ink-gray-6 hover:bg-surface-gray-2"
              aria-label="See the answers"
              @click="openResponses(form)"
            >
              <Inbox class="size-4" />
            </button>
            <button
              v-if="form.is_public && form.slug"
              class="flex size-9 shrink-0 items-center justify-center rounded-3 text-ink-gray-6 hover:bg-surface-gray-2"
              aria-label="Open the public link"
              @click="openPublic(form)"
            >
              <ExternalLink class="size-4" />
            </button>
            <button
              v-if="form.can_edit"
              class="mr-2 flex size-9 shrink-0 items-center justify-center rounded-3 text-ink-gray-6 hover:bg-surface-gray-2"
              aria-label="Edit this form"
              @click="openBuilder(form)"
            >
              <Pencil class="size-4" />
            </button>
          </li>
        </ul>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Button, Spinner, usePageMeta } from 'frappe-ui'
import {
  ChevronRight,
  ClipboardList,
  CloudOff,
  ExternalLink,
  Inbox,
  Pencil,
  Plus,
  RefreshCw,
} from 'lucide-vue-next'

import { appPageMeta } from '@/utils/documentTitle'
import SuiteLogo from '@/components/SuiteLogo.vue'
import { callOffline } from '@/utils/offline'
import { shortText } from '@/apps/forms/utils/format'

const router = useRouter()

const forms = ref([])
const loading = ref(true)
const error = ref('')
const offline = ref(false)

const summary = computed(() => {
  if (loading.value) return 'Loading…'
  const count = forms.value.length
  if (!count) return 'Nothing to fill in'
  return `${count} form${count === 1 ? '' : 's'}`
})

usePageMeta(() => appPageMeta('Forms', 'Forms'))

function messageOf(err, fallback) {
  return err?.messages?.[0] || err?.message || fallback
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const result = await callOffline('suite.suite_core.api.office_forms.list_forms')
    forms.value = Array.isArray(result.data) ? result.data : []
    offline.value = result.offline
  } catch (err) {
    offline.value = !!err?.offline
    error.value = messageOf(err, 'Could not load the forms.')
  } finally {
    loading.value = false
  }
}

function openForm(form) {
  router.push({ name: 'forms-form', params: { formName: form.name } })
}

function openBuilder(form) {
  if (form) {
    router.push({ name: 'forms-builder-edit', params: { formName: form.name } })
    return
  }
  router.push({ name: 'forms-builder' })
}

function openResponses(form) {
  router.push({ name: 'forms-responses', params: { formName: form.name } })
}

function openPublic(form) {
  const url = `${window.location.origin}/f/${form.slug}`
  window.open(url, '_blank', 'noopener')
}

onMounted(load)
</script>
