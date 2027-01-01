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
    Flow
  </Button>
</template>

<script setup lang="ts">
import { Button } from 'frappe-ui'

// Kept for backwards compatibility with the editor host pages; Flow's own
// launcher owns the conversation and document tools.
defineProps<{
  id: string
  name: string
  editor: 'writer' | 'present' | 'sheets' | 'pdf'
  canWrite?: boolean
  write?: unknown
}>()

type FlowLauncherWindow = Window & {
  flow?: { open: (options?: { session?: string }) => void; toggle: () => void }
}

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
