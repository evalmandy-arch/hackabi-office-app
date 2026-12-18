<!--
  The single AI surface for Writer, Present and Sheets. The engine docks are
  hidden; this drawer is mounted by every editor host page and talks through
  one agent session (useSuiteAgent) to the central gateway.
-->
<template>
  <aside
    v-if="open"
    class="absolute inset-x-0 bottom-0 z-40 flex max-h-[72%] flex-col border-t border-outline-gray-1 bg-surface-white shadow-lg sm:inset-y-0 sm:left-auto sm:right-0 sm:max-h-none sm:w-[380px] sm:border-l sm:border-t-0"
    style="background-color: var(--surface-white, #ffffff); color: #1b1e24; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 13px;"
    aria-label="Suite AI assistant"
  >
    <header class="flex shrink-0 items-center justify-between gap-2 border-b border-outline-gray-1 px-4 py-3">
      <div class="min-w-0">
        <div class="text-sm font-medium text-ink-gray-9">Suite AI</div>
        <div class="truncate text-xs text-ink-gray-5">{{ editorName }}</div>
      </div>
      <div class="flex items-center gap-1">
        <Button variant="ghost" :disabled="!messages.length" @click="emit('clear')">Clear</Button>
        <Button variant="ghost" aria-label="AI settings" @click="showSettings = !showSettings">⚙</Button>
        <Button variant="ghost" aria-label="Close AI assistant" @click="emit('close')">✕</Button>
      </div>
    </header>

    <div v-if="showSettings" class="shrink-0 border-b border-outline-gray-1 px-4 py-3">
      <label class="flex cursor-pointer items-start gap-2">
        <input
          type="checkbox"
          class="mt-0.5"
          :checked="alwaysAllow"
          @change="onAlwaysAllow"
        />
        <span>
          <span class="block font-medium">Always allow edits</span>
          <span class="block text-xs text-ink-gray-5">
            Skip future approval prompts. Every edit still runs through the editor and is audited.
          </span>
        </span>
      </label>
    </div>

    <div ref="transcript" class="flex-1 space-y-3 overflow-y-auto px-4 py-3">
      <div
        v-for="(message, index) in messages"
        :key="index"
        class="text-[13px] leading-[20px]"
        :class="message.role === 'user' ? 'text-ink-gray-9' : 'text-ink-gray-7'"
      >
        <div class="mb-0.5 text-xs font-medium uppercase tracking-wide text-ink-gray-5">
          {{ message.role === 'user' ? 'You' : message.role === 'tool' ? 'Edit' : 'Assistant' }}
        </div>
        <template v-if="message.role === 'tool'">
          <div
            v-for="(result, i) in message.results"
            :key="i"
            class="whitespace-pre-wrap"
            :class="result.isError ? 'text-ink-red-6' : 'text-ink-gray-7'"
          >
            {{ result.output }}
          </div>
        </template>
        <div v-if="message.role === 'user'" class="whitespace-pre-wrap">{{ displayUserText(message.text) }}</div>
        <div v-else class="ai-markdown" v-html="renderAiMarkdown(message.text)"></div>
      </div>

      <div v-if="busy" class="text-sm text-ink-gray-5">{{ messages.length ? 'Working…' : 'Starting the editor…' }}</div>
      <div v-if="error" class="text-sm text-ink-red-6">{{ error }}</div>
    </div>

    <div
      v-if="pending"
      class="shrink-0 space-y-2 border-t border-outline-amber-1 bg-surface-amber-1 px-4 py-3 text-sm"
    >
      <div class="font-medium text-ink-gray-9">Approve this edit?</div>
      <div class="text-ink-gray-7">{{ pending.label }}</div>
      <pre class="max-h-24 overflow-auto whitespace-pre-wrap text-xs text-ink-gray-6">{{ pending.input }}</pre>
      <div class="flex items-center gap-2">
        <Button variant="solid" @click="emit('approve')">Approve</Button>
        <Button variant="outline" @click="emit('reject')">Reject</Button>
      </div>
    </div>

    <div class="shrink-0 border-t border-outline-gray-1 p-3">
      <div v-if="!canWrite" class="mb-2 text-xs text-ink-gray-5">
        You have view access. The assistant can answer questions but cannot edit this file.
      </div>
      <textarea
        v-model="draft"
        rows="3"
        class="w-full resize-none rounded border border-outline-gray-2 bg-surface-white p-2 text-sm text-ink-gray-9 outline-none focus:border-outline-gray-4"
        placeholder="Ask about this document, or ask for an edit…"
        :disabled="busy"
        @keydown.enter.exact.prevent="submit"
      />
      <div class="mt-2 flex items-center justify-between gap-2">
        <span class="text-xs text-ink-gray-5">Enter to send · Shift+Enter for a new line</span>
        <div class="flex items-center gap-2">
          <Button v-if="busy" variant="outline" @click="emit('stop')">Stop</Button>
          <Button variant="solid" :disabled="busy || !draft.trim()" @click="submit">Send</Button>
        </div>
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { Button } from 'frappe-ui'
import { nextTick, ref, watch } from 'vue'

import type { AgentMessage } from '@/ai/agent-core/src'
import type { PendingApproval } from '@/ai/useSuiteAgent'
import { displayUserText, renderAiMarkdown } from '@/utils/aiMarkdown'

const props = defineProps<{
  open: boolean
  messages: readonly AgentMessage[]
  busy: boolean
  error: string
  pending: PendingApproval | null
  canWrite: boolean
  alwaysAllow: boolean
  editorName: string
}>()

const emit = defineEmits<{
  close: []
  send: [text: string]
  stop: []
  approve: []
  reject: []
  clear: []
  setAlwaysAllow: [value: boolean]
}>()

const draft = ref('')
const transcript = ref<HTMLElement | null>(null)
const showSettings = ref(false)

function onAlwaysAllow(event: Event) {
  emit('setAlwaysAllow', (event.target as HTMLInputElement).checked)
}

function scrollToLatest() {
  void nextTick(() => {
    if (transcript.value) transcript.value.scrollTop = transcript.value.scrollHeight
  })
}

watch(() => [props.messages.length, props.busy, Boolean(props.pending)], scrollToLatest)

function submit() {
  const text = draft.value.trim()
  if (!text || props.busy) return
  draft.value = ''
  emit('send', text)
}
</script>

<style scoped>
.ai-markdown :deep(p) { margin: 0 0 0.35rem; }
.ai-markdown :deep(p:last-child) { margin-bottom: 0; }
.ai-markdown :deep(ul), .ai-markdown :deep(ol) { margin: 0 0 0.35rem; padding-left: 1.25rem; }
.ai-markdown :deep(ul) { list-style: disc; }
.ai-markdown :deep(ol) { list-style: decimal; }
.ai-markdown :deep(h1), .ai-markdown :deep(h2), .ai-markdown :deep(h3), .ai-markdown :deep(h4) {
  font-weight: 600;
  margin: 0.4rem 0 0.2rem;
}
.ai-markdown :deep(code) {
  border-radius: 0.25rem;
  background: var(--surface-gray-10);
  padding: 0 0.2rem;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 0.85em;
}
</style>
