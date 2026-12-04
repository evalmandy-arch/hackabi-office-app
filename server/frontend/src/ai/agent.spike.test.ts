import { describe, expect, it, vi } from 'vitest'

import { AgentLoop } from './agent-core/src'
import type {
  AgentMessage,
  AgentStreamCallbacks,
  AgentToolCall,
  AgentTransport,
} from './agent-core/src'
import { createSuiteSkill, type SuiteTool, type SuiteToolContext } from './suiteSkill'
import { createEditorTools } from './suiteTools'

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

  it('asks for approval before every edit and audits the decision', async () => {
    const executed: string[] = []
    const audit: string[] = []
    const tool: SuiteTool = {
      definition: { name: 'insert_text', description: 'Insert text', inputSchema: { type: 'object' } },
      execute: (call) => {
        executed.push(String(call.input.text))
        return { output: 'inserted', summary: 'inserted text', mutated: true }
      },
    }
    const approved = { ...context, approved: new Set<string>() }
    const skill = createSuiteSkill({
      id: 'writer',
      systemPrompt: 'You edit documents.',
      tools: [tool],
      context: () => approved,
      requestApproval: async (call) => call.name === 'insert_text',
      audit: (entry) => audit.push(`${entry.tool}:${entry.approved}:${entry.ok}`),
    })

    const result = await skill.executeTool({ id: 't', name: 'insert_text', input: { text: 'hi' } })
    expect(result.output).toBe('inserted')
    expect(executed).toEqual(['hi'])
    expect(audit).toEqual(['insert_text:true:true'])
  })

  it('does not execute an edit the person rejected', async () => {
    const executed: string[] = []
    const tool: SuiteTool = {
      definition: { name: 'insert_text', description: 'Insert text', inputSchema: { type: 'object' } },
      execute: (call) => {
        executed.push(String(call.input.text))
        return { output: 'inserted', summary: 'inserted text', mutated: true }
      },
    }
    const skill = createSuiteSkill({
      id: 'writer',
      systemPrompt: 'You edit documents.',
      tools: [tool],
      context: () => context,
      requestApproval: () => false,
    })

    const result = await skill.executeTool({ id: 't', name: 'insert_text', input: { text: 'no' } })
    expect(result.isError).toBe(true)
    expect(result.output).toContain('did not approve')
    expect(executed).toEqual([])
  })
})

vi.mock('../utils/ai', () => ({
  ai: { turn: vi.fn() },
}))

import { ai } from '../utils/ai'
import { SuiteAgentTransport } from './suiteAgentTransport'

describe('SuiteAgentTransport', () => {
  it('finishes cleanly when the user cancels', () => {
    const turn = vi.mocked(ai.turn)
    turn.mockImplementation(() => new Promise(() => {}))
    const onDone = vi.fn()
    const onError = vi.fn()
    const transport = new SuiteAgentTransport()
    const handle = transport.stream(
      { system: 'sys', messages: [{ role: 'user', text: 'hi' }], tools: [] },
      {
        onDelta: () => {},
        onToolCall: () => {},
        onDone,
        onError,
      },
    )
    handle.cancel()
    expect(onDone).toHaveBeenCalledTimes(1)
    expect(onError).not.toHaveBeenCalled()
  })

  it('emits parsed tool calls from the gateway response', async () => {
    const turn = vi.mocked(ai.turn)
    turn.mockResolvedValue({
      choices: [{
        message: {
          content: '',
          tool_calls: [{
            id: 'call-1',
            type: 'function',
            function: { name: 'insert_text', arguments: '{"text":"hello"}' },
          }],
        },
      }],
    })
    const onToolCall = vi.fn()
    const onDone = vi.fn()
    new SuiteAgentTransport().stream(
      {
        system: 'sys',
        messages: [{ role: 'user', text: 'insert hello' }],
        tools: [{ name: 'insert_text', description: 'Insert text', inputSchema: { type: 'object' } }],
      },
      { onDelta: () => {}, onToolCall, onDone, onError: () => {} },
    )
    await new Promise((resolve) => setTimeout(resolve, 0))
    expect(onToolCall).toHaveBeenCalledWith({ id: 'call-1', name: 'insert_text', input: { text: 'hello' } })
    expect(onDone).toHaveBeenCalledTimes(1)
  })
})

describe('Suite editor tools', () => {
  it('only advertises actions the open editor can perform', () => {
    const basic = createEditorTools({
      insert: () => ({ ok: true }),
      replace: () => ({ ok: true }),
    })
    expect(basic.map((tool) => tool.definition.name)).toEqual(['insert_text', 'replace_selection'])

    const full = createEditorTools({
      insert: () => ({ ok: true }),
      replace: () => ({ ok: true }),
      comment: () => ({ ok: true }),
      send: () => ({ ok: true }),
    })
    expect(full.map((tool) => tool.definition.name)).toEqual([
      'insert_text',
      'replace_selection',
      'add_comment',
      'send_document',
    ])
  })
})
