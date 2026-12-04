/**
 * One agent session per open file, shared by every Suite editor.
 *
 * The conversation is keyed by (site, user, file id), not by editor. Reopening
 * the same document restores its thread; a different document gets its own.
 * Only transcript text is stored — no document bytes, keys or tool payloads.
 */
import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'

import { ai } from '@/utils/ai'

import { AgentLoop } from './agent-core/src'
import type { AgentMessage, AgentStreamHandle, AgentToolCall } from './agent-core/src'
import { SuiteAgentTransport } from './suiteAgentTransport'
import { createSuiteSkill, type SuiteTool, type SuiteToolContext } from './suiteSkill'

export interface SuiteAgentFile {
  id: string
  name: string
  editor: 'writer' | 'present' | 'sheets' | 'pdf'
  canWrite: boolean
}

export interface PendingApproval {
  call: AgentToolCall
  label: string
  input: string
  decide: (approved: boolean) => void
}

const HISTORY_LIMIT = 60

function storageKey(file: SuiteAgentFile, user: string): string {
  // With no open file (an editor's landing page) scope the thread to the editor
  // instead of sharing one `new` conversation across every app.
  return `suite-ai-history:${window.location.host}:${user}:${file.id || `${file.editor}-new`}`
}

function loadHistory(key: string): AgentMessage[] {
  try {
    const raw = window.localStorage.getItem(key)
    if (!raw) return []
    const parsed = JSON.parse(raw) as AgentMessage[]
    if (!Array.isArray(parsed)) return []
    return parsed
      .filter((message) => message && (message.role === 'user' || message.role === 'assistant' || message.role === 'tool'))
      .slice(-HISTORY_LIMIT)
  } catch {
    return []
  }
}

function saveHistory(key: string, messages: readonly AgentMessage[]): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(messages.slice(-HISTORY_LIMIT)))
  } catch {
    // A full or disabled localStorage must never break the editor.
  }
}

export function useSuiteAgent(
  file: () => SuiteAgentFile,
  tools: () => SuiteTool[] = () => [],
  user: () => string = () => 'Guest',
) {
  const key = computed(() => storageKey(file(), user()))
  const messages = ref<AgentMessage[]>([])
  const pending = ref<PendingApproval | null>(null)
  const busy = ref(false)
  const error = ref('')
  const alwaysAllow = ref(false)
  const loop = shallowRef<AgentLoop<string> | null>(null)
  let handle: AgentStreamHandle | null = null

  const context = (): SuiteToolContext => ({
    user: user(),
    tenant: window.location.host,
    approved: new Set<string>(),
  })

  onMounted(() => {
    if (user() !== 'Guest') {
      void ai.preferences()
        .then((value) => { alwaysAllow.value = value.always_allow_edit })
        .catch(() => {})
    }
  })

  function snapshot(): void {
    messages.value = [...(loop.value?.messages || [])]
    saveHistory(key.value, messages.value)
  }

  function buildLoop(): AgentLoop<string> {
    const current = loop.value
    if (current) return current
    const skill = createSuiteSkill({
      id: file().editor,
      systemPrompt:
        `You are the Suite AI assistant inside ${file().editor}. ` +
        'Use a tool only when the person asks for a document edit. ' +
        'Describe the proposed edit in plain language; every tool is approved by the person before it runs. ' +
        'If no tools are listed, answer questions only and never claim you changed the file.',
      tools: tools(),
      context,
      buildContext: () =>
        `Open ${file().editor} document: ${file().name || '(untitled)'}\n` +
        `File id: ${file().id || '(none)'}\n` +
        `Access: ${file().canWrite ? 'edit' : 'view only'}`,
      requestApproval: (call) => {
        if (alwaysAllow.value) return true
        return new Promise<boolean>((resolve) => {
          const definition = tools().find((tool) => tool.definition.name === call.name)
          pending.value = {
            call,
            label: definition?.definition.description || call.name,
            input: JSON.stringify(call.input),
            decide: (approved: boolean) => {
              pending.value = null
              resolve(approved)
            },
          }
        })
      },
      audit: (entry) => {
        void ai
          .auditTool({
            tool: entry.tool,
            file: file().id,
            approved: entry.approved,
            ok: entry.ok,
          })
          .catch(() => {})
      },
    })
    const next = new AgentLoop<string>({
      transport: new SuiteAgentTransport(),
      skill,
      captureSnapshot: () => '',
      // Wrap the document snapshot in a marker the engine needs but the chat
      // transcript does not: SuiteAiDock hides it from the user bubble.
      formatUserMessage: (instruction: string, context: string) =>
        context ? `${instruction}\n\n<context>\n${context}\n</context>` : instruction,
      events: {
        onText: snapshot,
        onToolStart: snapshot,
        onToolExecuted: snapshot,
        onTurnEnd: snapshot,
        onDone: () => {
          busy.value = false
          handle = null
          snapshot()
        },
        onError: (message) => {
          error.value = message
        },
      },
    })
    next.restore(loadHistory(key.value))
    loop.value = next
    snapshot()
    return next
  }

  function restore(): void {
    messages.value = loadHistory(key.value)
    loop.value = null
  }

  function send(text: string): void {
    const instruction = text.trim()
    if (!instruction || busy.value) return
    error.value = ''
    busy.value = true
    try {
      buildLoop().run(instruction)
      handle = { cancel: () => loop.value?.cancel() }
    } catch (cause) {
      busy.value = false
      error.value = cause instanceof Error ? cause.message : 'The AI request could not start.'
    }
  }

  function stop(): void {
    pending.value?.decide(false)
    handle?.cancel()
    handle = null
    busy.value = false
  }

  function clear(): void {
    stop()
    try {
      window.localStorage.removeItem(key.value)
    } catch {
      // ignore
    }
    messages.value = []
    loop.value = null
  }

  function setAlwaysAllow(value: boolean): void {
    const previous = alwaysAllow.value
    alwaysAllow.value = value
    void ai.setPreferences({ always_allow_edit: value })
      .catch(() => { alwaysAllow.value = previous })
  }

  onBeforeUnmount(() => {
    pending.value?.decide(false)
    handle?.cancel()
  })

  return {
    messages,
    pending,
    busy,
    error,
    send,
    stop,
    clear,
    restore,
    alwaysAllow,
    setAlwaysAllow,
    approve: () => pending.value?.decide(true),
    reject: () => pending.value?.decide(false),
  }
}
