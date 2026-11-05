import JSZip from 'jszip'
import { v4 as uuidv4 } from 'uuid'
import { call, useFileUpload, toast as nToast } from 'frappe-ui'
import { tabsIn, findTab } from '@/apps/writer/extensions/tabs'

const IMAGE_EXTENSIONS = {
  'image/png': 'png',
  'image/jpeg': 'jpg',
  'image/gif': 'gif',
  'image/bmp': 'bmp',
  'image/svg+xml': 'svg',
  'image/tiff': 'tiff',
}

// Upload an image found in the DOCX to the same endpoint the editor uses for
// pasted images, so it becomes a real file instead of inline base64. Each new
// embed is recorded in `uploaded` so a failed import can delete them again.
async function _uploadImage(element, fileId, uploaded) {
  const buffer = await element.readAsArrayBuffer()
  const ext = IMAGE_EXTENSIONS[element.contentType] || 'png'
  const file = new File([buffer], `image.${ext}`, {
    type: element.contentType || 'application/octet-stream',
  })
  const fileUpload = useFileUpload()
  const result = await fileUpload.upload(file, {
    params: { file_id: fileId },
    upload_endpoint: '/api/method/suite.writer.api.embed.add',
  })
  const id = new URLSearchParams(result.file_url.split('?')[1]).get('id')
  if (id) uploaded.push(id)
  return { src: result.file_url }
}

// An import uploads images before the content is inserted, so a failure part
// way through would leave files nothing points at. Delete them again.
async function _discardUploads(uploaded) {
  if (!uploaded.length) return
  try {
    await call('suite.drive.api.files.delete_entities', { entity_names: uploaded })
  } catch (e) {
    console.error('Could not remove images from the failed import:', e)
  }
}

// Make only the first row a header, like a manually created table. Mammoth
// marks either no row or every row as header, and an all-header table also
// makes "toggle header row" skip the first cell.
function _normaliseHeaderRow(table) {
  Array.from(table.rows).forEach((row, index) => {
    const wanted = index === 0 ? 'TH' : 'TD'
    for (const cell of Array.from(row.cells)) {
      if (cell.tagName === wanted) continue
      const replacement = document.createElement(wanted)
      for (const attr of Array.from(cell.attributes)) {
        replacement.setAttribute(attr.name, attr.value)
      }
      replacement.innerHTML = cell.innerHTML
      cell.replaceWith(replacement)
    }
  })
}

// Word often bolds every cell. A manually created table has no bold of its
// own — its header looks bold only because the theme styles <th>. Remove
// Word's bold so both tables look the same.
function _stripCellEmphasis(table) {
  for (const cell of Array.from(table.querySelectorAll('th, td'))) {
    for (const bold of Array.from(cell.querySelectorAll('strong, b'))) {
      bold.replaceWith(...bold.childNodes)
    }
  }
}

// Link targets are the one thing a .docx controls that we pass straight
// through, so allow only ordinary link protocols. The editor schema drops
// unsafe markup too, but this way the imported HTML is safe on its own.
const SAFE_LINK = /^(?:https?|mailto|tel|ftp|ftps|sms|xmpp):|^[#/]/i

function _sanitise(container) {
  for (const el of Array.from(container.querySelectorAll('*'))) {
    for (const { name } of Array.from(el.attributes)) {
      if (name.toLowerCase().startsWith('on')) el.removeAttribute(name)
    }
  }
  for (const link of Array.from(container.querySelectorAll('a[href]'))) {
    if (!SAFE_LINK.test(link.getAttribute('href').trim())) link.removeAttribute('href')
  }
  for (const el of Array.from(container.querySelectorAll('script, style, iframe, object, embed'))) {
    el.remove()
  }
}

// A blank Word cell, or one whose only content was emphasis stripped down to
// nothing above, has no block content left. The editor's table schema
// requires every cell to contain at least one block, so insertion fails
// with "Invalid content for node tableHeader: <>" unless we pad it back in.
function _ensureCellContent(table) {
  for (const cell of Array.from(table.querySelectorAll('th, td'))) {
    if (cell.children.length) continue
    const p = document.createElement('p')
    p.append(...cell.childNodes)
    cell.appendChild(p)
  }
}

// Clean the converted HTML, and give imported tables the same structure as
// manually created ones: one header row, no bold, no width attributes. The
// theme then styles them the same.
export function _normaliseHtml(html) {
  const container = document.createElement('div')
  container.innerHTML = html
  _sanitise(container)
  for (const table of Array.from(container.querySelectorAll('table'))) {
    _normaliseHeaderRow(table)
    _stripCellEmphasis(table)
    _ensureCellContent(table)
  }
  return container.innerHTML
}

// Word keeps the look of a plain document in styles.xml, not in the text:
// docDefaults holds the font (often a theme font), the size, and the paragraph
// spacing. Mammoth maps structure only, so a letter with no bold or headings
// arrived with none of that and looked nothing like the original. Read those
// defaults and put them back.
const TWIPS_PER_POINT = 20
const INLINE_CONTAINERS = new Set(['P', 'LI'])

async function _themeFont(zip, themeName) {
  const file = zip.file('word/theme/theme1.xml')
  if (!file) return null
  const theme = await file.async('string')
  const block = themeName?.toLowerCase().startsWith('major') ? 'majorFont' : 'minorFont'
  const match = theme.match(
    new RegExp(`<a:${block}>[\\s\\S]*?<a:latin typeface="([^"]*)"`),
  )
  return match?.[1] || null
}

export async function _readDocxDefaults(arrayBuffer) {
  try {
    const zip = await JSZip.loadAsync(arrayBuffer)
    const stylesFile = zip.file('word/styles.xml')
    if (!stylesFile) return null
    const styles = await stylesFile.async('string')

    const rPr = styles.match(/<w:rPrDefault>([\s\S]*?)<\/w:rPrDefault>/)?.[1] || ''
    const pPr = styles.match(/<w:pPrDefault>([\s\S]*?)<\/w:pPrDefault>/)?.[1] || ''

    const rFonts = rPr.match(/<w:rFonts[^>]*>/)?.[0] || ''
    let fontFamily = rFonts.match(/w:ascii="([^"]+)"/)?.[1] || null
    if (!fontFamily) fontFamily = await _themeFont(zip, rFonts.match(/w:asciiTheme="([^"]+)"/)?.[1])

    const halfPoints = Number(rPr.match(/<w:sz w:val="(\d+)"/)?.[1])
    const fontSize = halfPoints > 0 ? `${halfPoints / 2}pt` : null

    const spacing = pPr.match(/<w:spacing[^>]*>/)?.[0] || ''
    const line = Number(spacing.match(/w:line="(\d+)"/)?.[1])
    const rule = spacing.match(/w:lineRule="(\w+)"/)?.[1] || 'auto'
    const after = Number(spacing.match(/w:after="(\d+)"/)?.[1])

    const body = await zip.file('word/document.xml')?.async('string')

    return {
      fontFamily,
      fontSize,
      // line="276" means 276/240 of a line, i.e. 1.15.
      lineHeight: line && rule === 'auto' ? String(Math.round((line / 240) * 1000) / 1000) : null,
      marginAfter: after ? `${after / TWIPS_PER_POINT}pt` : null,
      headings: await _readHeadingStyles(zip, styles),
      runs: body ? _readColouredRuns(body) : [],
    }
  } catch (e) {
    // A .docx without the usual parts is not a reason to fail the import.
    console.warn('Could not read the document defaults:', e)
    return null
  }
}

const HEADING_LEVELS = [1, 2, 3, 4, 5, 6]

const _hexColor = (value) =>
  value && /^[0-9a-f]{6}$/i.test(value) ? `#${value.toLowerCase()}` : null

const _decodeXml = (text) =>
  text
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&apos;/g, "'")
    .replace(/&#(\d+);/g, (_, code) => String.fromCharCode(Number(code)))
    .replace(/&amp;/g, '&')

// A heading's look lives in its paragraph style, not on the text: mammoth maps
// <w:pStyle w:val="Heading1"/> to <h1> and leaves the colour to Word.
async function _readHeadingStyles(zip, styles) {
  const headings = {}
  for (const block of styles.match(/<w:style [\s\S]*?<\/w:style>/g) || []) {
    const id = block.match(/w:styleId="Heading([1-6])"/)?.[1]
    if (!id) continue
    const rPr = block.match(/<w:rPr>([\s\S]*?)<\/w:rPr>/)?.[1] || ''
    const rFonts = rPr.match(/<w:rFonts[^>]*>/)?.[0] || ''
    const halfPoints = Number(rPr.match(/<w:sz w:val="(\d+)"/)?.[1])
    headings[id] = {
      color: _hexColor(rPr.match(/<w:color w:val="([0-9A-Fa-f]{6})"/)?.[1]),
      fontFamily:
        rFonts.match(/w:ascii="([^"]+)"/)?.[1] ||
        (await _themeFont(zip, rFonts.match(/w:asciiTheme="([^"]+)"/)?.[1])),
      fontSize: halfPoints > 0 ? `${halfPoints / 2}pt` : null,
    }
  }
  return headings
}

// Every run that carries its own colour, in document order. Mammoth drops
// w:color entirely, so this list is matched back onto the HTML by text.
function _readColouredRuns(xml) {
  const runs = []
  for (const run of xml.match(/<w:r[ >][\s\S]*?<\/w:r>/g) || []) {
    const text = (run.match(/<w:t[^>]*>[^<]*<\/w:t>/g) || [])
      .map((t) => t.replace(/^<w:t[^>]*>/, '').replace(/<\/w:t>$/, ''))
      .join('')
    if (!text) continue
    runs.push({
      text: _decodeXml(text),
      color: _hexColor(run.match(/<w:color w:val="([0-9A-Fa-f]{6})"/)?.[1]),
    })
  }
  return runs
}

function _applyDocxDefaults(html, defaults) {
  if (!html || !defaults) return html
  const { fontFamily, fontSize, lineHeight, marginAfter } = defaults
  if (!fontFamily && !fontSize && !lineHeight && !marginAfter) return html

  const container = document.createElement('div')
  container.innerHTML = html

  // Only paragraph styles can live on <p>. Word's default font is a character
  // property, so it becomes a span around the text, which the editor turns
  // into a text style mark (the same one its font picker uses).
  const textStyle = [
    fontFamily && `font-family: ${fontFamily}`,
    fontSize && `font-size: ${fontSize}`,
  ].filter(Boolean).join('; ')

  for (const el of Array.from(container.querySelectorAll('p, li'))) {
    el.style.lineHeight = lineHeight || ''
    el.style.marginBottom = marginAfter || ''
    if (!textStyle || !el.firstChild) continue
    // Headings carry their own Word style and are already mapped by mammoth.
    if (!INLINE_CONTAINERS.has(el.tagName.toUpperCase())) continue
    if (el.querySelector('ul, ol, table')) continue
    const span = document.createElement('span')
    span.setAttribute('style', textStyle)
    while (el.firstChild) span.appendChild(el.firstChild)
    el.appendChild(span)
  }
  return container.innerHTML
}

// Take the text that mammoth produced and colour it the way Word did. The two
// are aligned by walking both text streams together, because Word's runs and
// the HTML text nodes do not necessarily split in the same places.
function _applyRunColours(container, runs) {
  if (!runs?.length) return
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT)
  const nodes = []
  while (walker.nextNode()) nodes.push(walker.currentNode)

  let run = 0
  let offset = 0
  const current = () => {
    while (run < runs.length && offset >= runs[run].text.length) {
      run += 1
      offset = 0
    }
    return run < runs.length ? runs[run] : null
  }

  for (const node of nodes) {
    const value = node.nodeValue
    if (!value) continue
    const pieces = []
    let i = 0
    while (i < value.length) {
      const active = current()
      if (!active) {
        pieces.push({ text: value.slice(i), color: null })
        break
      }
      if (value[i] !== active.text[offset]) {
        // Word and the HTML disagree about whitespace or a soft break. Skip the
        // odd character rather than letting every later colour shift.
        if (/\s/.test(value[i])) {
          pieces.push({ text: value[i], color: null })
          i += 1
        } else {
          offset += 1
        }
        continue
      }
      pieces.push({ text: value[i], color: active.color })
      i += 1
      offset += 1
    }
    if (!pieces.some((piece) => piece.color)) continue

    const fragment = document.createDocumentFragment()
    let pending = ''
    let pendingColor = null
    const flush = () => {
      if (!pending) return
      if (pendingColor) {
        const span = document.createElement('span')
        span.setAttribute('style', `color: ${pendingColor}`)
        span.textContent = pending
        fragment.appendChild(span)
      } else {
        fragment.appendChild(document.createTextNode(pending))
      }
      pending = ''
    }
    for (const piece of pieces) {
      if (piece.color !== pendingColor) {
        flush()
        pendingColor = piece.color
      }
      pending += piece.text
    }
    flush()
    node.replaceWith(fragment)
  }
}

function _applyImportedStyling(html, styles) {
  if (!html || !styles) return html
  const container = document.createElement('div')
  container.innerHTML = html

  for (const level of HEADING_LEVELS) {
    const style = styles.headings?.[level]
    if (!style) continue
    const css = [
      style.color && `color: ${style.color}`,
      style.fontFamily && `font-family: ${style.fontFamily}`,
    ]
      .filter(Boolean)
      .join('; ')
    if (!css) continue
    for (const el of Array.from(container.querySelectorAll(`h${level}`))) {
      // The editor's heading node has no style attribute, so the colour would be
      // dropped on the way in. A span inside it survives as a text style.
      const span = document.createElement('span')
      span.setAttribute('style', css)
      while (el.firstChild) span.appendChild(el.firstChild)
      el.appendChild(span)
    }
  }

  _applyRunColours(container, styles.runs)
  return container.innerHTML
}

// Parses a .docx into HTML entirely in the browser (via mammoth).
export async function _convertDocxToHtml(file, fileId, uploaded) {
  const mammoth = await import('mammoth')
  const arrayBuffer = await file.arrayBuffer()
  const { value: html, messages } = await mammoth.convertToHtml(
    { arrayBuffer },
    { convertImage: mammoth.images.imgElement((el) => _uploadImage(el, fileId, uploaded)) },
  )
  if (!html) return { html, messages }
  const styles = await _readDocxDefaults(arrayBuffer)
  const withDefaults = _applyDocxDefaults(_normaliseHtml(html), styles)
  return { html: _applyImportedStyling(withDefaults, styles), messages }
}

function _insertAtEnd(editor, html) {
  editor.chain().focus().insertContentAt(editor.state.doc.content.size, html).run()
}

// Put the imported content in a new tab. If the document has no tabs yet, its
// current content is moved into one first so nothing already written is lost.
// createTab() focuses the new tab by itself.
function _insertInNewTab(editor, html, label) {
  if (!tabsIn(editor.state.doc).length) editor.commands.wrapInTab()
  const id = uuidv4()
  editor.commands.createTab({ id, label })
  const tab = findTab(editor.state.doc, id)
  if (!tab) return _insertAtEnd(editor, html) // shouldn't happen; don't lose content
  // createTab() adds an empty paragraph — swap it for the imported content.
  editor.commands.insertContentAt(
    { from: tab.pos + 1, to: tab.pos + tab.node.nodeSize - 1 },
    html,
  )
}

/**
 * Import a .docx into the open document. An empty document takes the content
 * directly; otherwise it goes into a new tab so existing work is untouched.
 */
export async function importDocx(file, { editor, currentFileId }) {
  const ed = editor.value
  if (!ed) return
  // Images are uploaded while converting, so anything that fails after that
  // has to take its uploads back down with it.
  const uploaded = []
  try {
    const { html, messages } = await _convertDocxToHtml(file, currentFileId, uploaded)
    if (!html) {
      await _discardUploads(uploaded)
      nToast.error('The document appears to be empty.')
      return
    }
    if (ed.isEmpty) _insertAtEnd(ed, html)
    else _insertInNewTab(ed, html, file.name.replace(/\.docx$/i, ''))

    if (messages?.some((m) => m.type === 'error')) {
      nToast.error('Document imported, but some content could not be converted.')
    } else {
      nToast.success('Document imported successfully.')
    }
  } catch (e) {
    console.error(e)
    await _discardUploads(uploaded)
    nToast.error('Failed to import DOCX file.')
  }
}
