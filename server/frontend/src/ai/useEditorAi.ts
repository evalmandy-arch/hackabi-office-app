/** The AI dock wiring shared by the three WASM editor host pages. */
import { ref } from 'vue'

import { useSuiteAgent, type SuiteAgentFile } from './useSuiteAgent'
import { createEditorTools, type SuiteWriteAdapter } from './suiteTools'

/** Frappe sets `user_id`; reading it here keeps the dock out of session-boot mocks. */
function currentUser(): string {
  const match = document.cookie.match(/(?:^|;\s*)user_id=([^;]+)/)
  const user = decodeURIComponent(match?.[1] || '').replace(/^"|"$/g, '')
  return user || 'Guest'
}

const noWrite: SuiteWriteAdapter = {
  insert: () => ({ ok: false, message: 'This editor cannot insert text yet.' }),
  replace: () => ({ ok: false, message: 'This editor cannot replace text yet.' }),
}

export function useEditorAi(file: () => SuiteAgentFile, write: () => SuiteWriteAdapter | undefined) {
  const open = ref(false)
  const agent = useSuiteAgent(
    file,
    () => (file().canWrite ? createEditorTools(write() || noWrite) : []),
    currentUser,
  )

  function toggle() {
    open.value = !open.value
    if (open.value) agent.restore()
    else agent.stop()
  }

  return { open, toggle, ...agent }
}
