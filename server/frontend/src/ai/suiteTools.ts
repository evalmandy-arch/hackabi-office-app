/**
 * The four document actions the Suite agent may propose. Every one is routed
 * back through the open engine's own write path (one undo step), never through
 * a host-side serializer. `useSuiteAgent` approves each call before it runs.
 */
import type { SuiteTool } from './suiteSkill'

export interface SuiteWriteResult {
  ok: boolean
  message?: string
}

export interface SuiteWriteAdapter {
  insert(text: string): Promise<SuiteWriteResult> | SuiteWriteResult
  replace(text: string): Promise<SuiteWriteResult> | SuiteWriteResult
  comment?(text: string): Promise<SuiteWriteResult> | SuiteWriteResult
  send?(text: string): Promise<SuiteWriteResult> | SuiteWriteResult
}

const textSchema = {
  type: 'object',
  properties: { text: { type: 'string' } },
  required: ['text'],
}

async function run(
  label: string,
  action: (() => Promise<SuiteWriteResult> | SuiteWriteResult) | undefined,
  text: unknown,
): Promise<SuiteWriteResult> {
  if (!action) throw new Error(`${label} is not available in this editor.`)
  const value = String(text ?? '')
  if (label !== 'Send' && !value.trim()) throw new Error('There is no text to apply.')
  const result = await action()
  if (!result.ok) throw new Error(result.message || `${label} was refused.`)
  return result
}

export function createEditorTools(adapter: SuiteWriteAdapter): SuiteTool[] {
  const tools: SuiteTool[] = [
    {
      definition: {
        name: 'insert_text',
        description: 'Insert the given text at the caret in the open document.',
        inputSchema: textSchema,
      },
      async execute(call) {
        const result = await run('Insert', () => adapter.insert(String(call.input.text ?? '')), call.input.text)
        return { output: result.message || 'Text inserted.', summary: 'Inserted text', mutated: true }
      },
    },
    {
      definition: {
        name: 'replace_selection',
        description: 'Replace the current selection with the given text.',
        inputSchema: textSchema,
      },
      async execute(call) {
        const result = await run('Replace', () => adapter.replace(String(call.input.text ?? '')), call.input.text)
        return { output: result.message || 'Selection replaced.', summary: 'Replaced selection', mutated: true }
      },
    },
  ]
  // Only advertise actions the open editor actually implements. Writer's
  // engine bridge, for example, supports insert/replace but not comments or
  // sharing; advertising those would produce a failed tool call after approval.
  if (adapter.comment) {
    tools.push({
      definition: {
        name: 'add_comment',
        description: 'Add the given text as a comment on the current selection.',
        inputSchema: textSchema,
      },
      async execute(call) {
        const result = await run('Comment', () => adapter.comment?.(String(call.input.text ?? '')), call.input.text)
        return { output: result.message || 'Comment added.', summary: 'Added a comment', mutated: true }
      },
    })
  }
  if (adapter.send) {
    tools.push({
      definition: {
        name: 'send_document',
        description: 'Share the open document with its current collaborators.',
        inputSchema: { type: 'object', properties: { text: { type: 'string' } } },
        consequential: true,
      },
      async execute(call) {
        const result = await run('Send', () => adapter.send?.(String(call.input.text ?? '')), call.input.text ?? '')
        return { output: result.message || 'Document sent.', summary: 'Sent the document', mutated: true }
      },
    })
  }
  return tools
}
