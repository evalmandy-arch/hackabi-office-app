/**
 * The Suite's implementation of GenOffice's `AgentTransport` seam.
 *
 * This is the spike version: it talks to the existing, non-streaming
 * `suite.suite_core.api.ai.chat` endpoint and emits one delta. The server will
 * gain a streaming endpoint with tool calls before this ships; the interface
 * stays the same when that happens.
 */
import { ai } from '../utils/ai'
import type {
  AgentMessage,
  AgentStreamCallbacks,
  AgentStreamHandle,
  AgentToolDef,
  AgentTransport,
} from './agent-core/src'

type ChatMessage = { role: string; content: string }

function toChatMessage(message: AgentMessage): ChatMessage[] {
  if (message.role === 'user' || message.role === 'assistant') {
    return [{ role: message.role, content: message.text }]
  }
  // The current Frappe endpoint only accepts system/user/assistant. Tool
  // results are folded into a user turn until the streaming endpoint lands.
  return [
    {
      role: 'user',
      content: `Tool results:\n${message.results
        .map((result) => `${result.name}: ${result.output}`)
        .join('\n')}`,
    },
  ]
}

function describeTools(tools: readonly AgentToolDef[]): string {
  if (!tools.length) return '(none)'
  return tools
    .map((tool) => `${tool.name}: ${JSON.stringify(tool.inputSchema)}`)
    .join('\n')
}

export class SuiteAgentTransport implements AgentTransport {
  constructor(private readonly workflow = 'chat') {}

  stream(
    request: { system: string; messages: AgentMessage[]; tools: AgentToolDef[] },
    callbacks: AgentStreamCallbacks,
  ): AgentStreamHandle {
    const controller = new AbortController()
    let settled = false
    let onAbort = () => {}
    const settle = (run: () => void) => {
      if (settled) return
      settled = true
      controller.signal.removeEventListener('abort', onAbort)
      run()
    }
    onAbort = () => settle(() => callbacks.onDone())
    controller.signal.addEventListener('abort', onAbort, { once: true })
    const system = `${request.system}\n\nTools available to this run:\n${describeTools(request.tools)}`
    const messages = [
      { role: 'system', content: system },
      ...request.messages.flatMap(toChatMessage),
    ]

    void ai
      .chat({ messages }, this.workflow, controller.signal)
      .then((result) =>
        settle(() => {
          const choices = result.choices as Array<{ message?: { content?: string } }> | undefined
          const text = String(choices?.[0]?.message?.content ?? '')
          if (text) callbacks.onDelta(text)
          callbacks.onStopReason?.('stop')
          callbacks.onDone()
        }),
      )
      .catch((error: unknown) =>
        settle(() => {
          if (controller.signal.aborted) {
            callbacks.onDone()
            return
          }
          callbacks.onError(error instanceof Error ? error.message : String(error))
          callbacks.onDone()
        }),
      )

    return {
      cancel: () => controller.abort(),
    }
  }
}
