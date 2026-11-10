<template>
  <!-- The form builder: design, share, then add questions. Saving builds a
       real fillable PDF and files it in Drive under "Forms". -->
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
            {{ isNew ? 'New form' : 'Edit form' }}
          </h1>
          <p class="truncate text-p-sm text-ink-gray-5">
            {{ fields.length }} field{{ fields.length === 1 ? '' : 's' }}
            <template v-if="pdfUrl"> · PDF in Drive</template>
          </p>
        </div>
        <button
          v-if="!isNew"
          class="flex size-9 shrink-0 items-center justify-center rounded-3 text-ink-gray-6 hover:bg-surface-gray-2"
          aria-label="Delete this form"
          @click="confirmingDelete = true"
        >
          <Trash2 class="size-4" />
        </button>
        <Button
          variant="solid"
          :loading="saving"
          :disabled="offline"
          label="Save"
          @click="save"
        />
      </div>

      <div
        v-if="confirmingDelete"
        class="mt-2 flex flex-wrap items-center gap-2 rounded-3 bg-surface-red-1 px-3 py-2"
      >
        <p class="min-w-0 flex-1 text-p-sm text-ink-red-7">
          Delete this form and its PDF? This cannot be undone.
        </p>
        <Button
          variant="solid"
          theme="red"
          size="sm"
          :loading="deleting"
          label="Delete"
          @click="removeForm"
        />
        <Button
          variant="subtle"
          size="sm"
          label="Cancel"
          @click="confirmingDelete = false"
        />
      </div>
    </header>

    <div
      v-if="offline"
      class="flex items-center gap-2 border-b border-outline-amber-1 bg-surface-amber-1 px-4 py-2 text-p-sm text-ink-amber-7"
    >
      <CloudOff class="size-4 shrink-0" />
      Building a form needs a connection. Everything already saved is still
      here.
    </div>

    <div class="mx-auto min-h-0 w-full max-w-3xl flex-1 overflow-y-auto px-4 pb-28 pt-3">
      <div
        v-if="loading"
        class="flex items-center justify-center gap-2 py-16 text-p-base text-ink-gray-5"
      >
        <Spinner class="size-4" />
        Loading…
      </div>

      <template v-else>
        <!-- Basics -->
        <FormControl
          v-model="title"
          type="text"
          label="Form title"
          variant="outline"
          size="md"
          maxlength="140"
          placeholder="e.g. Customer feedback"
        />

        <FormControl
          v-model="description"
          type="textarea"
          label="Description"
          variant="outline"
          size="md"
          :rows="3"
          maxlength="2000"
          class="mt-4"
          placeholder="Shown under the title."
        />

        <!-- Sharing -->
        <div class="mt-6 rounded-4 border border-outline-gray-2 p-3">
          <div class="flex items-start justify-between gap-3">
            <div class="min-w-0">
              <p class="text-p-base font-medium text-ink-gray-8">Accept answers from anyone</p>
              <p class="text-p-sm text-ink-gray-5">
                A public link that works without an account — for surveys,
                feedback and customers.
              </p>
            </div>
            <Checkbox
              v-model="settings.is_public"
              size="md"
            />
          </div>

          <div v-if="settings.is_public" class="mt-3">
            <p v-if="publicUrl" class="break-all rounded-3 bg-surface-gray-2 px-3 py-2 text-p-sm text-ink-gray-7">
              {{ publicUrl }}
            </p>
            <p v-else class="text-p-sm text-ink-gray-5">
              Save the form to get its link.
            </p>
            <div class="mt-2 flex flex-wrap gap-2">
              <Button
                v-if="publicUrl"
                variant="outline"
                size="sm"
                :icon-left="Link2"
                label="Copy link"
                @click="copyLink"
              />
              <Button
                v-if="publicUrl"
                variant="outline"
                size="sm"
                :icon-left="ExternalLink"
                label="Open"
                @click="openPublic"
              />
            </div>
          </div>

          <div class="mt-3 flex flex-wrap gap-4">
            <Checkbox v-model="settings.collect_name" label="Ask for a name" size="md" />
            <Checkbox v-model="settings.collect_email" label="Ask for an email" size="md" />
          </div>
        </div>

        <!-- Look -->
        <h2 class="mt-6 text-p-base font-medium text-ink-gray-8">Look</h2>
        <div class="mt-2 grid grid-cols-2 gap-3">
          <div>
            <FormControl
              v-model="settings.theme_color"
              type="text"
              label="Theme colour"
              variant="outline"
              placeholder="#001F54"
            />
            <p class="mt-1.5 text-p-xs text-ink-gray-5">Default is Deep Navy <code>#001F54</code>.</p>
          </div>
          <div>
            <FormControl
              v-model="settings.background_color"
              type="text"
              label="Background"
              variant="outline"
            />
          </div>
        </div>

        <div class="mt-3 flex flex-wrap gap-2">
          <Button variant="outline" size="sm" label="Cover picture" @click="pickImage('cover_image')" />
          <Button v-if="settings.cover_image" variant="ghost" size="sm" label="Remove cover" @click="settings.cover_image = ''" />
          <Button variant="outline" size="sm" label="Logo" @click="pickImage('logo_image')" />
          <Button v-if="settings.logo_image" variant="ghost" size="sm" label="Remove logo" @click="settings.logo_image = ''" />
          <Button variant="outline" size="sm" label="Background picture" @click="pickImage('background_image')" />
          <Button v-if="settings.background_image" variant="ghost" size="sm" label="Remove background" @click="settings.background_image = ''" />
        </div>

        <div v-if="settings.cover_image || settings.logo_image" class="mt-3 rounded-3 border border-outline-gray-2 p-2">
          <img v-if="settings.cover_image" :src="settings.cover_image" alt="" class="h-24 w-full rounded-2 object-cover" />
          <img v-if="settings.logo_image" :src="settings.logo_image" alt="" class="mt-2 max-h-10 max-w-[120px] object-contain" />
        </div>

        <input ref="imagePicker" type="file" accept="image/*" class="hidden" @change="imagePicked" />

        <FormControl
          v-model="settings.confirmation_message"
          type="text"
          label="Message after sending"
          variant="outline"
          size="md"
          class="mt-4"
          maxlength="300"
          placeholder="Thank you — your answer has been saved."
        />

        <p v-if="error" class="mt-3 rounded-3 bg-surface-red-1 px-3 py-2 text-p-sm text-ink-red-6">
          {{ error }}
        </p>

        <!-- Questions -->
        <h2 class="mt-6 text-p-base font-medium text-ink-gray-8">Questions</h2>
        <p v-if="!fields.length" class="mt-1 text-p-sm text-ink-gray-5">
          Add your first question below.
        </p>

        <ol class="mt-2 space-y-3">
          <li
            v-for="(field, index) in fields"
            :key="field.key"
            class="rounded-4 border border-outline-gray-2 bg-surface-base p-3"
          >
            <div class="flex items-start gap-2">
              <span class="mt-2 w-5 shrink-0 text-p-sm text-ink-gray-4">
                {{ index + 1 }}
              </span>
              <div class="min-w-0 flex-1">
                <FormControl
                  v-model="field.label"
                  type="text"
                  variant="outline"
                  size="md"
                  maxlength="200"
                  :placeholder="placeholderFor(field.type)"
                />
                <div class="mt-2 flex flex-wrap items-center gap-2">
                  <FormControl
                    v-model="field.type"
                    type="select"
                    variant="outline"
                    size="sm"
                    :options="fieldTypeOptions"
                    @update:model-value="typeChanged(field)"
                  />
                  <Checkbox
                    v-if="canBeRequired(field.type)"
                    v-model="field.required"
                    label="Required"
                    size="md"
                  />
                  <Checkbox
                    v-if="index > 0"
                    v-model="field.new_page"
                    label="Start new page"
                    size="md"
                  />
                </div>

                <FormControl
                  v-if="hasOptions(field.type)"
                  v-model="field.optionsText"
                  type="textarea"
                  label="Choices, one per line"
                  variant="outline"
                  :rows="3"
                  class="mt-2"
                  placeholder="Excellent&#10;Good&#10;Poor"
                />

                <div v-if="field.type === 'scale'" class="mt-2 grid grid-cols-2 gap-2">
                  <FormControl
                    v-model.number="field.min"
                    type="number"
                    label="From"
                    variant="outline"
                    size="sm"
                    :min="0"
                    :max="9"
                  />
                  <FormControl
                    v-model.number="field.max"
                    type="number"
                    label="To"
                    variant="outline"
                    size="sm"
                    :min="2"
                    :max="10"
                  />
                  <FormControl v-model="field.min_label" type="text" variant="outline" placeholder="Label for the lowest" />
                  <FormControl v-model="field.max_label" type="text" variant="outline" placeholder="Label for the highest" />
                </div>

                <div v-if="field.type === 'image'" class="mt-2">
                  <Button variant="outline" size="sm" label="Choose picture" @click="pickFieldImage(field)" />
                  <img v-if="field.image" :src="field.image" alt="" class="mt-2 max-h-32 rounded-3 object-cover" />
                  <FormControl
                    v-model="field.caption"
                    type="text"
                    variant="outline"
                    size="sm"
                    class="mt-2"
                    maxlength="300"
                    placeholder="Caption (optional)"
                  />
                </div>

                <FormControl
                  v-if="!isLayout(field.type)"
                  v-model="field.help"
                  type="text"
                  variant="outline"
                  size="sm"
                  class="mt-2"
                  maxlength="300"
                  placeholder="Hint under the question (optional)"
                />
              </div>

              <div class="flex shrink-0 flex-col gap-1">
                <button
                  class="flex size-7 items-center justify-center rounded-2 text-ink-gray-5 hover:bg-surface-gray-2 disabled:opacity-30"
                  :disabled="index === 0"
                  aria-label="Move up"
                  @click="move(index, -1)"
                >
                  <ArrowUp class="size-4" />
                </button>
                <button
                  class="flex size-7 items-center justify-center rounded-2 text-ink-gray-5 hover:bg-surface-gray-2 disabled:opacity-30"
                  :disabled="index === fields.length - 1"
                  aria-label="Move down"
                  @click="move(index, 1)"
                >
                  <ArrowDown class="size-4" />
                </button>
                <button
                  class="flex size-7 items-center justify-center rounded-2 text-ink-gray-5 hover:bg-surface-gray-2"
                  aria-label="Remove question"
                  @click="remove(index)"
                >
                  <Trash2 class="size-4" />
                </button>
              </div>
            </div>
          </li>
        </ol>

        <h2 class="mt-6 text-p-base font-medium text-ink-gray-8">Add a question</h2>
        <div class="mt-2 flex flex-wrap gap-2">
          <Button
            v-for="(label, value) in FIELD_TYPES"
            :key="value"
            variant="outline"
            size="sm"
            :label="label"
            @click="add(value)"
          />
        </div>
      </template>
    </div>

    <div
      v-if="!loading"
      class="sticky bottom-0 border-t border-outline-gray-1 bg-surface-base px-4 py-3"
    >
      <Button
        class="w-full"
        variant="solid"
        :loading="saving"
        :disabled="offline"
        :label="isNew ? 'Create form and PDF' : 'Save and rebuild PDF'"
        @click="save"
      />
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Button, Checkbox, FormControl, Spinner, call, toast, usePageMeta } from 'frappe-ui'
import {
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  CloudOff,
  ExternalLink,
  Link2,
  Trash2,
} from 'lucide-vue-next'

import { appPageMeta } from '@/utils/documentTitle'
import { callOffline, isOffline } from '@/utils/offline'

const FIELD_TYPES = {
  text: 'Short answer',
  textarea: 'Long answer',
  radio: 'Multiple choice',
  checkboxes: 'Checkboxes',
  select: 'Dropdown',
  scale: 'Linear scale',
  number: 'Number',
  date: 'Date',
  time: 'Time',
  email: 'Email',
  phone: 'Phone',
  signature: 'Signature',
  file: 'File upload',
  image: 'Picture',
  heading: 'Section heading',
  paragraph: 'Instructions',
}

const route = useRoute()
const router = useRouter()

const title = ref('')
const description = ref('')
const fields = ref([])
const settings = reactive({
  is_public: false,
  collect_name: false,
  collect_email: false,
  cover_image: '',
  logo_image: '',
  background_image: '',
  background_color: '#f6f7fb',
  theme_color: '#001F54',
  confirmation_message: 'Thank you — your answer has been saved.',
})
const loading = ref(true)
const saving = ref(false)
const deleting = ref(false)
const confirmingDelete = ref(false)
const error = ref('')
const offline = ref(false)
const pdfUrl = ref('')
const publicUrl = ref('')
const uploadingImage = ref(false)
const imagePicker = ref(null)
let imageTarget = null

const formName = computed(() => String(route.params.formName || ''))
const isNew = computed(() => !formName.value)
const fieldTypeOptions = computed(() =>
  Object.entries(FIELD_TYPES).map(([value, label]) => ({ label, value })),
)

usePageMeta(() => appPageMeta(isNew.value ? 'New form' : 'Edit form', 'Forms'))

let counter = 0

function nextKey() {
  counter += 1
  return `f${Date.now().toString(36)}${counter}`
}

function placeholderFor(type) {
  return FIELD_TYPES[type] || 'Question'
}

function isLayout(type) {
  return type === 'heading' || type === 'paragraph' || type === 'image'
}

function canBeRequired(type) {
  return !isLayout(type)
}

function hasOptions(type) {
  return type === 'radio' || type === 'checkboxes' || type === 'select'
}

function add(type) {
  fields.value.push({
    key: nextKey(),
    label: '',
    type,
    required: type === 'text' || type === 'email',
    new_page: false,
    optionsText: '',
    help: '',
    image: '',
    caption: '',
    min: 1,
    max: 5,
    min_label: '',
    max_label: '',
  })
}

function typeChanged(field) {
  if (!canBeRequired(field.type)) field.required = false
}

function move(index, delta) {
  const next = index + delta
  if (next < 0 || next >= fields.value.length) return
  const rows = fields.value.slice()
  const [row] = rows.splice(index, 1)
  rows.splice(next, 0, row)
  fields.value = rows
}

function remove(index) {
  fields.value.splice(index, 1)
}

function messageOf(err, fallback) {
  return err?.messages?.[0] || err?.message || fallback
}

function goBack() {
  router.back()
}

// ---------------------------------------------------------------------------
// Pictures
// ---------------------------------------------------------------------------

function pickImage(target) {
  imageTarget = target
  imagePicker.value?.click()
}

function pickFieldImage(field) {
  imageTarget = field
  imagePicker.value?.click()
}

async function imagePicked(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file || !imageTarget) return
  uploadingImage.value = true
  try {
    const url = await uploadPicture(file)
    if (!url) {
      toast.error('The picture did not upload.')
      return
    }
    if (typeof imageTarget === 'string') settings[imageTarget] = url
    else imageTarget.image = url
    toast.success('Picture added.')
    imageTarget = null
  } catch (err) {
    toast.error(messageOf(err, 'Could not upload that picture.'))
  } finally {
    uploadingImage.value = false
  }
}

async function uploadPicture(file) {
  const body = new FormData()
  body.append('file', file)
  if (formName.value) body.append('name', formName.value)
  const token =
    (typeof window !== 'undefined' &&
      (window.csrf_token || window.frappe?.csrf_token)) ||
    ''
  const response = await fetch(
    '/api/method/suite.suite_core.api.office_forms.upload_image',
    {
      method: 'POST',
      credentials: 'include',
      headers: token ? { 'X-Frappe-CSRF-Token': token } : {},
      body,
    },
  )
  if (!response.ok) throw new Error('Upload failed.')
  const payload = await response.json()
  return payload?.message?.file_url || ''
}

// ---------------------------------------------------------------------------
// Load / save
// ---------------------------------------------------------------------------

async function load() {
  loading.value = true
  if (isOffline()) {
    offline.value = true
    loading.value = false
    error.value = 'Building a form needs a connection.'
    return
  }
  if (isNew.value) {
    offline.value = false
    loading.value = false
    if (!fields.value.length) add('text')
    return
  }
  try {
    const result = await callOffline('suite.suite_core.api.office_forms.get_form', {
      name: formName.value,
    })
    const form = result.data || {}
    title.value = form.title || ''
    description.value = form.description || ''
    pdfUrl.value = form.pdf_file || ''
    publicUrl.value = form.public_url || ''
    for (const key of Object.keys(settings)) {
      if (key in form) settings[key] = form[key]
    }
    fields.value = (form.fields || []).map((field, index, all) => ({
      key: field.key,
      label: field.label || '',
      type: field.type || 'text',
      required: !!field.required,
      new_page: index > 0 && Number(field.page || 1) > Number(all[index - 1].page || 1),
      optionsText: (field.options || []).join('\n'),
      help: field.help || '',
      image: field.image || '',
      caption: field.caption || '',
      min: field.min ?? 1,
      max: field.max ?? 5,
      min_label: field.min_label || '',
      max_label: field.max_label || '',
    }))
    offline.value = result.offline
  } catch (err) {
    error.value = messageOf(err, 'Could not open this form.')
  } finally {
    loading.value = false
  }
}

async function save() {
  if (saving.value) return
  error.value = ''

  if (!title.value.trim()) {
    error.value = 'Give the form a title.'
    return
  }
  if (!fields.value.length) {
    error.value = 'Add at least one question.'
    return
  }
  const needsOptions = fields.value.find(
    (field) => hasOptions(field.type) && !field.optionsText.trim(),
  )
  if (needsOptions) {
    error.value = `"${needsOptions.label || 'Multiple choice'}" needs at least one choice.`
    return
  }

  const payload = fields.value.map((field) => ({
    key: field.key,
    label: field.label.trim() || placeholderFor(field.type),
    type: field.type,
    required: field.required ? 1 : 0,
    new_page: field.new_page ? 1 : 0,
    options: field.optionsText
      .split('\n')
      .map((row) => row.trim())
      .filter(Boolean),
    help: field.help.trim(),
    image: field.image || '',
    caption: field.caption || '',
    width: 'full',
    min: field.min,
    max: field.max,
    min_label: field.min_label || '',
    max_label: field.max_label || '',
  }))

  saving.value = true
  try {
    const result = await call('suite.suite_core.api.office_forms.save_form', {
      name: formName.value || null,
      title: title.value.trim(),
      description: description.value.trim(),
      fields: JSON.stringify(payload),
      settings: JSON.stringify(settings),
    })
    pdfUrl.value = result?.pdf_file || ''
    publicUrl.value = result?.public_url || ''
    toast.success(result?.pdf_file ? 'Form saved with its PDF.' : 'Form saved.')
    router.replace({ name: 'forms-form', params: { formName: result.name } })
  } catch (err) {
    error.value = messageOf(err, 'Could not save the form.')
  } finally {
    saving.value = false
  }
}

async function removeForm() {
  if (deleting.value || isNew.value) return
  deleting.value = true
  try {
    await call('suite.suite_core.api.office_forms.delete_form', {
      name: formName.value,
    })
    toast.success('Form deleted.')
    router.replace({ name: 'forms-home' })
  } catch (err) {
    toast.error(messageOf(err, 'Could not delete the form.'))
  } finally {
    deleting.value = false
  }
}

async function copyLink() {
  try {
    await navigator.clipboard.writeText(publicUrl.value)
    toast.success('Link copied.')
  } catch {
    window.prompt('Copy this link:', publicUrl.value)
  }
}

function openPublic() {
  window.open(publicUrl.value, '_blank', 'noopener')
}

onMounted(load)
</script>
