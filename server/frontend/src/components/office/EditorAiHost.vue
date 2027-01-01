<!--
  The single AI entry point for every editor engine: opens Frappe Flow's own
  launcher panel (the same UI, agents, models and provider configuration as
  /flow). No editor owns a provider key, agent or model selector.
-->
<template>
  <Button
    class="absolute bottom-4 right-4 z-40 shadow-md"
    style="background-color: var(--surface-gray-10); color: var(--ink-base)"
    variant="solid"
    aria-label="Open Flow"
    @click="openFlow"
  >
    <span class="inline-flex items-center gap-1.5">
      <img :src="flowLogo" class="h-4 w-4 shrink-0" alt="" />
      <span>Flow</span>
    </span>
  </Button>
</template>

<script setup lang="ts">
import { Button } from 'frappe-ui'
import { onBeforeUnmount } from 'vue'

import type { SuiteWriteAdapter } from '@/ai/suiteTools'
import flowLogo from '@/assets/app-logos/flow.png'
import { registerFlowEditor } from '@/utils/flowEditorBridge'

const props = defineProps<{
  id: string
  name: string
  editor: 'writer' | 'present' | 'sheets' | 'pdf'
  canWrite?: boolean
  write?: SuiteWriteAdapter | unknown
  read?: (request?: { max_chars?: number }) => Promise<{
    title?: string
    text?: string
    truncated?: boolean
  }>
}>()

type FlowLauncherWindow = Window & {
  flow?: { open: (options?: { session?: string }) => void; toggle: () => void }
}

// The launcher's document tools ask this page for the open document's identity
// and content, and route approved edits through the editor's own write path.
const unregister = registerFlowEditor({
  info: () => ({
    editor: props.editor,
    id: props.id || '',
    name: props.name || '',
    canWrite: Boolean(props.canWrite),
  }),
  read: async (request) => {
    if (!props.read) return { title: props.name || '', text: '' }
    return props.read(request)
  },
  write: async (action, text) => {
    if (!props.canWrite) {
      return { ok: false, message: 'You have view-only access to this file.' }
    }
    const adapter = props.write as SuiteWriteAdapter | undefined
    const fn = action === 'replace' ? adapter?.replace : adapter?.insert
    if (!fn) return { ok: false, message: 'This editor cannot apply that edit.' }
    return await fn(text)
  },
})
onBeforeUnmount(unregister)

function openFlow() {
  const api = (window as FlowLauncherWindow).flow
  if (api) {
    api.open()
    return
  }
  // Flow launcher not resolved (e.g. permissions): fall back to the full Flow page.
  window.location.assign('/flow')
}
</script>
