<template>
  <Button class="engine-ai-button" variant="subtle" title="Ask AI about this file" @click="open = true">
    AI
  </Button>

  <Dialog v-model:open="open" size="lg">
    <template #title>
      <div class="truncate text-xl-semibold text-ink-gray-8">AI · {{ fileName }}</div>
    </template>
    <template #default>
      <div class="space-y-4">
        <div class="flex flex-wrap gap-2">
          <Button
            v-for="a in ACTIONS"
            :key="a.value"
            size="sm"
            :variant="action === a.value ? 'solid' : 'outline'"
            @click="pick(a.value)"
          >{{ a.label }}</Button>
        </div>

        <TextInput
          v-if="action === 'ask'"
          v-model="question"
          placeholder="Ask a question about this file"
          @keydown.enter="run"
        />

        <div v-if="error" class="text-sm text-ink-red-6">{{ error }}</div>
        <div v-else-if="loading" class="text-sm text-ink-gray-6">Thinking…</div>
        <div
          v-else-if="result"
          class="max-h-96 overflow-y-auto whitespace-pre-wrap rounded-4 border border-outline-gray-2 bg-surface-gray-1 p-3 text-sm text-ink-gray-8"
        >{{ result }}</div>
        <div v-else-if="aiUnavailable" class="text-sm text-ink-gray-7">
          This site has no AI provider configured, so AI actions do nothing. Ask an administrator to set
          <code>office_ai</code> in the site config.
        </div>
        <div v-else class="text-sm text-ink-gray-6">
          Choose an action, or ask a question about this file.
        </div>
      </div>
    </template>
    <template #actions>
      <Button variant="outline" @click="open = false">Close</Button>
      <Button
        v-if="result"
        variant="outline"
        @click="copyAnswer"
      >{{ copied ? 'Copied' : 'Copy answer' }}</Button>
      <Button variant="solid" :loading="loading" @click="run">{{ actionLabel }}</Button>
    </template>
  </Dialog>
</template>

<script setup>
import { Button, Dialog, TextInput, call, toast } from 'frappe-ui'
import { computed, ref, watch } from 'vue'

/**
 * The one AI affordance in the Suite.
 *
 * Every Office engine hands its text to this button the same way — as a Drive
 * file id — and the server extracts just that text itself (DOCX paragraph
 * text, XLSX cell values, PPTX slide text). The provider sees the text, not
 * the file, and never sees anything the caller could not read. There is no
 * provider wired by default, so the button is useful only after an admin sets
 * `office_ai` in the site config; the panel says so plainly.
 */
const props = defineProps({
  file: { type: String, required: true },
  fileName: { type: String, default: '' },
})

const open = ref(false)
const loading = ref(false)
const result = ref('')
const error = ref('')
const copied = ref(false)
const question = ref('')
const action = ref('summarise')
const aiUnavailable = ref(false)

const ACTIONS = [
  { value: 'summarise', label: 'Summarise' },
  { value: 'key-points', label: 'Key points' },
  { value: 'todos', label: 'Action items' },
  { value: 'review', label: 'Review' },
  { value: 'ask', label: 'Ask' },
  { value: 'translate', label: 'Translate' },
]

const actionLabel = computed(() => {
  if (action.value === 'ask') return question.value.trim() ? 'Ask' : 'Ask a question'
  return ACTIONS.find((a) => a.value === action.value)?.label ?? 'Run'
})

function pick(value) {
  action.value = value
  result.value = ''
  error.value = ''
  copied.value = false
}

watch(open, async (isOpen) => {
  if (!isOpen || result.value || loading.value) return
  // The first open asks whether this site has a provider at all, so the
  // button does not look broken while it is really just unconfigured.
  try {
    const status = await call('suite.drive.api.office.ai_status')
    aiUnavailable.value = !status?.configured
  } catch {
    aiUnavailable.value = true
  }
})

async function run() {
  if (loading.value || aiUnavailable.value) return
  if (action.value === 'ask' && !question.value.trim()) {
    error.value = 'Write a question first.'
    return
  }
  loading.value = true
  result.value = ''
  error.value = ''
  copied.value = false
  try {
    const payload = await call('suite.drive.api.office.ai_file', {
      file: props.file,
      action: action.value,
      question: question.value.trim(),
      language: 'en',
    })
    result.value = payload?.text || '(the provider returned an empty answer)'
  } catch (cause) {
    const message = cause?.messages?.[0] || cause?.message || 'The AI could not answer.'
    if (/not set up yet/i.test(message)) {
      aiUnavailable.value = true
      return
    }
    error.value = message
  } finally {
    loading.value = false
  }
}

async function copyAnswer() {
  if (!result.value) return
  try {
    await navigator.clipboard.writeText(result.value)
    copied.value = true
    toast.success('Answer copied')
  } catch {
    copied.value = false
  }
}
</script>
