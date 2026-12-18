/**
 * Tiny, safe markdown renderer for AI chat text.
 *
 * AI output is untrusted: escape everything first, build a restricted set of
 * tags, then sanitise. No attributes, no raw HTML, no links are allowed through.
 */
import DOMPurify from 'dompurify'

const ALLOWED_TAGS = ['p', 'strong', 'em', 'code', 'pre', 'ul', 'ol', 'li', 'h1', 'h2', 'h3', 'h4', 'br']

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function inline(text: string): string {
  const code: string[] = []
  let out = text.replace(/`([^`]+)`/g, (_match, body: string) => {
    code.push(`<code>${body}</code>`)
    return `\u0000${code.length - 1}\u0000`
  })
  out = out
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*\w])\*([^*\n]+)\*/g, '$1<em>$2</em>')
    .replace(/(^|[^_\w])_([^_\n]+)_/g, '$1<em>$2</em>')
  return out.replace(/\u0000(\d+)\u0000/g, (_match, index: string) => code[Number(index)] || '')
}

export function renderAiMarkdown(text: string): string {
  const lines = escapeHtml(text || '').split(/\r?\n/)
  const html: string[] = []
  let list: 'ul' | 'ol' | null = null

  const closeList = () => {
    if (list) html.push(`</${list}>`)
    list = null
  }

  for (const line of lines) {
    const heading = line.match(/^(#{1,4})\s+(.*)$/)
    const bullet = line.match(/^\s*[-*]\s+(.*)$/)
    const ordered = line.match(/^\s*\d+[.)]\s+(.*)$/)
    if (heading) {
      closeList()
      const level = Math.min(heading[1].length, 4)
      html.push(`<h${level}>${inline(heading[2])}</h${level}>`)
    } else if (bullet || ordered) {
      const kind: 'ul' | 'ol' = ordered ? 'ol' : 'ul'
      if (list !== kind) {
        closeList()
        html.push(`<${kind}>`)
        list = kind
      }
      html.push(`<li>${inline((bullet || ordered)![1])}</li>`)
    } else if (!line.trim()) {
      closeList()
      html.push('<br>')
    } else {
      closeList()
      html.push(`<p>${inline(line)}</p>`)
    }
  }
  closeList()
  return DOMPurify.sanitize(html.join(''), { ALLOWED_TAGS, ALLOWED_ATTR: [] })
}

/** Hide the machine-only document snapshot that is appended to each request. */
export function displayUserText(text: string): string {
  return text.replace(/<context>[\s\S]*?<\/context>/g, '').trim()
}
