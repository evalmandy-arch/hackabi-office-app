// Multi-page forms: fields carry a `page` number from the server. Split
// them into one page at a time so a respondent finishes page 1 before page 2
// unlocks. Old forms (no page numbers) are a single page.
export function formPages(fields) {
  const list = Array.isArray(fields) ? fields : []
  if (!list.length) return [[]]
  const pages = new Map()
  list.forEach((field) => {
    const raw = Number(field?.page)
    const key = Number.isFinite(raw) && raw > 0 ? raw : 1
    if (!pages.has(key)) pages.set(key, [])
    pages.get(key).push(field)
  })
  const keys = [...pages.keys()].sort((a, b) => a - b)
  if (!keys.length) return [[]]
  return keys.map((key) => pages.get(key))
}

export function missingOnPage(fields, values, attachments) {
  const missing = []
  for (const field of fields || []) {
    if (!field?.required) continue
    if (['heading', 'paragraph', 'image'].includes(field.type)) continue
    const value = values?.[field.key]
    if (field.type === 'file') {
      if (!attachments?.[field.key] && !String(value ?? '').trim()) missing.push(field.label)
      continue
    }
    if (Array.isArray(value)) {
      if (!value.length) missing.push(field.label)
    } else if (value === true) {
      // answered
    } else if (!String(value ?? '').trim()) {
      missing.push(field.label)
    }
  }
  return missing
}
