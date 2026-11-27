import { describe, expect, it, vi } from 'vitest'

import { AgentLoop } from './agent-core/src'
import type {
  AgentMessage,
  AgentStreamCallbacks,
  AgentToolCall,
  AgentTransport,
} from './agent-core/src'
import { createSuiteSkill, type SuiteTool, type SuiteToolContext } from './suiteSkill'

const context: SuiteToolContext = {
  user: 'evalmandy@gmail.com',
  tenant: 'desk.hackabi.com',
  approved: new Set<string>(),
}

function scriptedTransport(
  script: Array<(callbacks: AgentStreamCallbacks) => void>,
): AgentTransport {
  let turn = 0
  return {
    stream(
      _request: { system: string; messages: AgentMessage[]; tools: unknown[] },
      callbacks: AgentStreamCallbacks,
    ) {
      const step = script[turn++]
      if (step) queueMicrotask(() => step(callbacks))
      return { cancel: () => {} }
    },
  }
}

const flush = () => new Promise((resolve) => setTimeout(resolve, 0))

describe('Suite agent skill seam', () => {
  it('runs one tool call with a Frappe-scoped user and rolls back via the engine snapshot', async () => {
    const executed: AgentToolCall[] = []
    const writeDoc: SuiteTool = {
      definition: {
        name: 'write_doc',
        description: 'Insert text into the open document',
        inputSchema: { type: 'object', properties: { text: { type: 'string' } } },
      },
      execute(call, toolContext) {
        executed.push(call)
        expect(toolContext.user).toBe('evalmandy@gmail.com')
        expect(toolContext.tenant).toBe('desk.hackabi.com')
        return { output: `inserted ${String(call.input.text)}`, summary: 'inserted text', mutated: true }
      },
    }
    const skill = createSuiteSkill({
      id: 'writer',
      systemPrompt: 'You edit the open document.',
      tools: [writeDoc],
      context: () => context,
      buildContext: () => 'OPEN DOCUMENT: report.docx',
    })
    const transport = scriptedTransport([
      (callbacks) => {
        callbacks.onToolCall({ id: 't1', name: 'write_doc', input: { text: 'Hello' } })
        callbacks.onDone()
      },
      (callbacks) => {
        callbacks.onDelta('Done')
        callbacks.onDone()
      },
    ])
    const onToolExecuted = vi.fn()
    const onDone = vi.fn()
    const loop = new AgentLoop({
      transport,
      skill,
      captureSnapshot: () => 'ENGINE-SNAPSHOT',
      events: { onToolExecuted, onDone },
    })

    loop.run('write hello')
    await flush()
    await flush()

    expect(executed).toHaveLength(1)
    expect(onToolExecuted).toHaveBeenCalledWith(
      expect.objectContaining({ snapshotBefore: 'ENGINE-SNAPSHOT' }),
    )
    expect(onDone).toHaveBeenCalledWith({ text: 'Done', cancelled: false, turnLimit: false })
    expect(loop.messages.map((message) => message.role)).toEqual([
      'user',
      'assistant',
      'tool',
      'assistant',
    ])
  })

  it('refuses consequential tools without approval and guards against false claims', async () => {
    const sendMail: SuiteTool = {
      definition: {
        name: 'send_mail',
        description: 'Send a draft email',
        inputSchema: { type: 'object' },
      },
      consequential: true,
      execute: () => ({ output: 'sent', summary: 'email sent', mutated: true }),
    }
    const skill = createSuiteSkill({
      id: 'mail',
      systemPrompt: 'You draft email.',
      tools: [sendMail],
      context: () => context,
    })

    const refused = await skill.executeTool({ id: 'x', name: 'send_mail', input: {} })
    expect(refused.isError).toBe(true)
    expect(refused.output).toContain('needs explicit approval')
    expect(
      skill.verifyResponse?.('I sent the email.', [{ name: 'send_mail', ok: false }]),
    ).toMatch(/did not perform|not performed|not claim/i)

    const approvedContext = { ...context, approved: new Set(['send_mail']) }
    const approvedSkill = createSuiteSkill({
      id: 'mail',
      systemPrompt: 'You draft email.',
      tools: [sendMail],
      context: () => approvedContext,
    })
    const allowed = await approvedSkill.executeTool({ id: 'y', name: 'send_mail', input: {} })
    expect(allowed.isError).toBeUndefined()
    expect(approvedSkill.verifyResponse?.('I sent the email.', [{ name: 'send_mail', ok: true }])).toBeNull()
  })
})

vi.mock('../utils/ai', () => ({
  ai: { chat: vi.fn() },
}))

import { ai } from '../utils/ai'
import { SuiteAgentTransport } from './suiteAgentTransport'

describe('SuiteAgentTransport', () => {
  it('finishes cleanly when the user cancels', () => {
    const chat = vi.mocked(ai.chat)
    chat.mockImplementation(() => new Promise(() => {}))
    const onDone = vi.fn()
    const onError = vi.fn()
    const transport = new SuiteAgentTransport('chat')
    const handle = transport.stream(
      { system: 'sys', messages: [{ role: 'user', text: 'hi' }], tools: [] },
      {
        onDelta: () => {},
        onDone,
        onError,
      },
    )
    handle.cancel()
    expect(onDone).toHaveBeenCalledTimes(1)
    expect(onError).not.toHaveBeenCalled()
  })
})
