import { call } from 'frappe-ui'

/**
 * The single client entry point for every PDF operation in the Suite.
 * Drive, Mail, Writer, Sheets and Slides must all call this helper rather than
 * reaching for a local converter. The browser only talks to the same-origin
 * Suite endpoint; the PDF service is never exposed to it.
 */

export type PdfToolResult = {
  name: string
  file_name: string
  url: string
}

export async function runPdfTool(
  tool: string,
  files: string[] = [],
  options: Record<string, unknown> = {},
): Promise<PdfToolResult> {
  return (await call('suite.suite_core.api.pdf.run', {
    tool,
    files: JSON.stringify(files),
    options: JSON.stringify(options),
  })) as PdfToolResult
}

export async function listPdfFiles(kind = 'pdf', limit = 100): Promise<{ name: string; file_name: string }[]> {
  return ((await call('suite.drive.api.office.list_files', { kind, limit })) || []) as {
    name: string
    file_name: string
  }[]
}

export function openPdfTools(file?: string): void {
  window.location.href = file ? `/pdf?file=${encodeURIComponent(file)}` : '/pdf'
}
