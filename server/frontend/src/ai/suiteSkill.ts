/**
 * A Suite skill is the host-side bridge between one AI workflow and the tools
 * the current user may actually call. It is the only place that decides
 * whether a tool is allowed, whether a consequential action was approved, and
 * how a tool result reaches the agent loop.
 */
import type {
  AgentSkill,
  AgentToolCall,
  AgentToolDef,
  ExecutedToolCall,
  ToolExecution,
} from './agent-core/src'

export interface SuiteToolContext {
  /** Frappe session user, never the service account. */
  user: string
  /** Tenant/site the request belongs to. */
  tenant: string
  /** Tool names the person explicitly approved for this run. */
  approved: ReadonlySet<string>
}

export interface SuiteToolResult {
  output: string
  summary: string
  mutated?: boolean
}

export interface SuiteTool {
  definition: AgentToolDef
  /** Send/share/delete/sign tools must be approved before they can run. */
  consequential?: boolean
  execute(call: AgentToolCall, context: SuiteToolContext): Promise<SuiteToolResult> | SuiteToolResult
}

const CONSEQUENTIAL_CLAIMS = /\b(i (sent|deleted|shared|removed|signed)|i've (sent|deleted|shared|removed|signed))\b/i

function refusedTool(name: string, reason: string): ToolExecution {
  return { output: `Refused ${name}: ${reason}`, summary: `${name} refused`, isError: true }
}

export function createSuiteSkill(options: {
  id: string
  systemPrompt: string
  tools: SuiteTool[]
  context: () => SuiteToolContext
  buildContext?: () => string
}): AgentSkill {
  const byName = new Map(options.tools.map((tool) => [tool.definition.name, tool]))

  return {
    id: options.id,
    systemPrompt: options.systemPrompt,
    tools: options.tools.map((tool) => tool.definition),
    buildContext: options.buildContext,

    executeTool(call: AgentToolCall): ToolExecution | Promise<ToolExecution> {
      const tool = byName.get(call.name)
      if (!tool) return refusedTool(call.name, 'not in this workflow')
      const context = options.context()
      if (!context.user || context.user === 'Guest') {
        return refusedTool(call.name, 'not signed in')
      }
      if (tool.consequential && !context.approved.has(call.name)) {
        return refusedTool(call.name, 'needs explicit approval')
      }
      return Promise.resolve(tool.execute(call, context)).then((result) => ({
        output: result.output,
        summary: result.summary,
        mutated: result.mutated,
      }))
    },

    verifyResponse(finalText: string, executed: readonly ExecutedToolCall[]): string | null {
      if (!CONSEQUENTIAL_CLAIMS.test(finalText)) return null
      const consequential = options.tools.filter((tool) => tool.consequential).map((tool) => tool.definition.name)
      const succeeded = executed.some((entry) => entry.ok && consequential.includes(entry.name))
      if (succeeded) return null
      return 'Do not claim an approved action ran. Either call the approved tool now or say plainly that it was not performed.'
    },
  }
}
