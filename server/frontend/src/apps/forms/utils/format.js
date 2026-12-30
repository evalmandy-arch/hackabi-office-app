// Formatting helpers shared by the Forms screens.

/** A form description is a paragraph of plain text, not markup. */
export function shortText(text, limit = 160) {
  const value = String(text || '').replace(/\s+/g, ' ').trim()
  if (value.length <= limit) return value
  return value.slice(0, limit - 1).trimEnd() + '…'
}

/** Select and Link options are newline-separated in the DocType. */
export function optionList(options) {
  return String(options || '')
    .split('\n')
    .map((item) => item.trim())
    .filter(Boolean)
}

export function isDate(fieldtype) {
  return fieldtype === 'Date'
}

export function isDateTime(fieldtype) {
  return fieldtype === 'Datetime'
}

export function isTime(fieldtype) {
  return fieldtype === 'Time'
}

export function isNumber(fieldtype) {
  return ['Int', 'Float', 'Currency', 'Percent'].includes(fieldtype)
}

export function isLongText(fieldtype) {
  return ['Text', 'Small Text', 'Long Text', 'Text Editor'].includes(fieldtype)
}

export function isSelect(fieldtype) {
  return fieldtype === 'Select'
}

export function isCheck(fieldtype) {
  return fieldtype === 'Check'
}

export function isLink(fieldtype) {
  return fieldtype === 'Link' || fieldtype === 'Dynamic Link'
}

export function isAttach(fieldtype) {
  return fieldtype === 'Attach' || fieldtype === 'Attach Image'
}

/**
 * Frappe stores a Datetime as "YYYY-MM-DD HH:MM:SS". `<input type="datetime-local">`
 * wants "YYYY-MM-DDTHH:MM".
 */
export function toLocalInput(value, fieldtype) {
  const text = String(value || '').trim()
  if (!text) return ''
  if (isDateTime(fieldtype)) return text.replace(' ', 'T').slice(0, 16)
  if (isDate(fieldtype)) return text.slice(0, 10)
  if (isTime(fieldtype)) return text.slice(0, 5)
  return text
}

export function fromLocalInput(value, fieldtype) {
  const text = String(value || '').trim()
  if (!text) return ''
  if (isDateTime(fieldtype) && text.length === 16) return text.replace('T', ' ') + ':00'
  return text
}
