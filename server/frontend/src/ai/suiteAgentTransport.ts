/**
 * The Suite's `AgentTransport` over the central Frappe/LiteLLM gateway.
 *
 * One turn is one `suite.suite_core.api.ai.turn` call: the Frappe endpoint owns
 * the key and the workflow, describes tools to the model, and returns the
 * assistant message. The transport only translates between the agent-core
 * message shape and Chat Completions — it never executes a tool itself.
 */
import { ai } from '../utils/ai'
import type {
  AgentMessage,
  AgentStreamCallbacks,
  AgentStreamHandle,
  AgentToolCall,
  AgentToolDef,
  AgentTransport,
} from './agent-core/src'

type ChatMessage = Record<string, unknown>

function toChatMessages(messages: readonly AgentMessage[]): ChatMessage[] {
  const out: ChatMessage[] = []
  for (const message of messages) {
    if (message.role === 'user' || message.role === 'assistant') {
      const content = message.text || ''
      if (message.role === 'assistant' && message.toolCalls?.length) {
        out.push({
          role: 'assistant',
          content: content || null,
          tool_calls: message.toolCalls.map((call) => ({
            id: call.id,
            type: 'function',
            function: { name: call.name, arguments: JSON.stringify(call.input) },
          })),
        })
      } else {
        out.push({ role: message.role, content })
      }
      continue
    }
    for (const result of message.results) {
      out.push({
        role: 'tool',
        tool_call_id: result.id,
        name: result.name,
        content: result.output,
      })
    }
  }
  return out
}

function parseToolCall(raw: unknown): AgentToolCall | null {
  const call = raw as { id?: unknown; function?: { name?: unknown; arguments?: unknown } } | null
  if (!call?.id || !call.function?.name) return null
  let input: Record<string, unknown> = {}
  try {
    const parsed = JSON.parse(String(call.function.arguments || '{}')) as Record<string, unknown>
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) input = parsed
  } catch {
    return { id: String(call.id), name: String(call.function.name), input: {}, inputError: 'Invalid tool arguments.' }
  }
  return { id: String(call.id), name: String(call.function.name), input }
}

export class SuiteAgentTransport implements AgentTransport {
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

    const messages: ChatMessage[] = [
      { role: 'system', content: request.system },
      ...toChatMessages(request.messages),
    ]
    const tools = request.tools.map((tool) => ({
      type: 'function',
      function: {
        name: tool.name,
        description: tool.description,
        parameters: tool.inputSchema,
      },
    }))

    void ai
      .turn({ messages, tools }, controller.signal)
      .then((result) =>
        settle(() => {
          const choice = (result.choices as Array<{ message?: Record<string, unknown> }> | undefined)?.[0]
          const message = choice?.message || {}
          const text = String(message.content || '')
          if (text) callbacks.onDelta(text)
          for (const raw of (message.tool_calls as unknown[]) || []) {
            const call = parseToolCall(raw)
            if (call) callbacks.onToolCall(call)
          }
          callbacks.onStopReason?.(message.tool_calls ? 'tool_calls' : 'stop')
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

    return { cancel: () => controller.abort() }
  }
}
