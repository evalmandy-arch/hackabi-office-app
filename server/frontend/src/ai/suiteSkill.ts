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

export interface SuiteAuditEntry {
  tool: string
  user: string
  tenant: string
  approved: boolean
  ok: boolean
  summary: string
}

export function createSuiteSkill(options: {
  id: string
  systemPrompt: string
  tools: SuiteTool[]
  context: () => SuiteToolContext
  buildContext?: () => string
  /**
   * When present, EVERY tool call must be approved by the person before it
   * runs. Absent for legacy callers: only consequential tools need a prior
   * `context.approved` entry.
   */
  requestApproval?: (call: AgentToolCall, context: SuiteToolContext) => Promise<boolean> | boolean
  audit?: (entry: SuiteAuditEntry) => void
}): AgentSkill {
  const byName = new Map(options.tools.map((tool) => [tool.definition.name, tool]))

  return {
    id: options.id,
    systemPrompt: options.systemPrompt,
    tools: options.tools.map((tool) => tool.definition),
    buildContext: options.buildContext,

    async executeTool(call: AgentToolCall): Promise<ToolExecution> {
      const tool = byName.get(call.name)
      if (!tool) return refusedTool(call.name, 'not in this workflow')
      const context = options.context()
      if (!context.user || context.user === 'Guest') {
        return refusedTool(call.name, 'not signed in')
      }

      let approved = true
      if (options.requestApproval) {
        approved = await options.requestApproval(call, context)
        if (!approved) return refusedTool(call.name, 'you did not approve this edit')
      } else if (tool.consequential && !context.approved.has(call.name)) {
        return refusedTool(call.name, 'needs explicit approval')
      }

      try {
        const result = await tool.execute(call, context)
        options.audit?.({
          tool: call.name,
          user: context.user,
          tenant: context.tenant,
          approved,
          ok: true,
          summary: result.summary,
        })
        return { output: result.output, summary: result.summary, mutated: result.mutated }
      } catch (cause) {
        const message = cause instanceof Error ? cause.message : 'the edit could not be applied'
        options.audit?.({
          tool: call.name,
          user: context.user,
          tenant: context.tenant,
          approved,
          ok: false,
          summary: message,
        })
        return { output: `${call.name} failed: ${message}`, summary: `${call.name} failed`, isError: true }
      }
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
