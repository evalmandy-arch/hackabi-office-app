import { describe, expect, it } from 'vitest'

import { displayUserText, renderAiMarkdown } from './aiMarkdown'

describe('AI chat rendering', () => {
  it('renders headings, lists and inline emphasis', () => {
    const html = renderAiMarkdown('### Title\n- **bold** item\n- `code` item')
    expect(html).toContain('<h3>Title</h3>')
    expect(html).toContain('<strong>bold</strong>')
    expect(html).toContain('<code>code</code>')
    expect(html).toContain('<ul>')
  })

  it('strips scripts and attributes from untrusted model text', () => {
    const html = renderAiMarkdown('<img src=x onerror=alert(1)>hello **world**')
    expect(html).not.toContain('<img')
    expect(html).toContain('&lt;img')
    expect(html).toContain('<strong>world</strong>')
  })

  it('hides machine-only document context from the user bubble', () => {
    expect(displayUserText('Summarise this\n\n<context>\nOpen writer document\n</context>')).toBe('Summarise this')
  })
})
