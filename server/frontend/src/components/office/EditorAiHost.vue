<!--
  One AI entry point for every WASM editor: a floating button and the shared
  SuiteAiDrawer. Host pages only pass their file identity and their engine's
  write adapter; all conversation, approval and audit state lives here.
-->
<template>
  <Button
    v-if="!open"
    class="absolute bottom-4 right-4 z-40 shadow-md"
    style="background-color: var(--surface-gray-10); color: var(--ink-base)"
    variant="solid"
    aria-label="Open Suite AI assistant"
    @click="toggle"
  >
    AI
  </Button>
  <SuiteAiDock
    :open="open"
    :messages="messages"
    :busy="busy"
    :error="error"
    :pending="pending"
    :can-write="canWrite"
    :always-allow="alwaysAllow"
    :editor-name="name || editor"
    @close="toggle"
    @send="send"
    @stop="stop"
    @approve="approve"
    @reject="reject"
    @clear="clear"
    @set-always-allow="setAlwaysAllow"
  />
</template>

<script setup lang="ts">
import { Button } from 'frappe-ui'

import { useEditorAi } from '@/ai/useEditorAi'
import type { SuiteWriteAdapter } from '@/ai/suiteTools'

import SuiteAiDock from './SuiteAiDock.vue'

const props = withDefaults(defineProps<{
  id: string
  name: string
  editor: 'writer' | 'present' | 'sheets' | 'pdf'
  canWrite?: boolean
  write?: SuiteWriteAdapter
}>(), { canWrite: false })

const {
  open,
  toggle,
  messages,
  pending,
  busy,
  error,
  send,
  stop,
  approve,
  reject,
  clear,
  alwaysAllow,
  setAlwaysAllow,
} = useEditorAi(
  () => ({ id: props.id, name: props.name, editor: props.editor, canWrite: props.canWrite }),
  () => props.write,
)
</script>
