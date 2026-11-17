// What the Suite's own editor can open, and how Drive gets a Word file there.
//
// Drive can only hand the Writer editor a document it already owns: /writer/w/<id>
// resolves a File row and then its Writer Document. An uploaded .docx has no
// Writer Document, so it needs one created first, and the conversion has to
// happen in the editor (mammoth runs in the browser).
//
// So Drive creates the empty document, then navigates with ?importFrom=<file>
// and Document.vue imports the original into it. The uploaded file is left
// untouched, so nothing is converted destructively.
import { toast } from 'frappe-ui'
import { createDocument } from '@/apps/drive/resources/files'

// Every extension the Suite has an editor for (the owned engines above). Kept in
// step with TYPE_BY_EXT in suite/drive/api/office.py: that function is the one
// that actually decides, and this list only avoids offering a preview that
// would fail.
const OFFICE_EXTENSIONS = new Set([
  // word processors
  'docx',
  'docm',
  'dotx',
  'dotm',
  'odt',
  'ott',
  'rtf',
  'txt',
  'html',
  'md',
  'epub',
  'fb2',
  'doc',
  'pages',
  'wps',
  // spreadsheets
  'xlsx',
  'xlsm',
  'xlsb',
  'xltx',
  'xltm',
  'xls',
  'ods',
  'ots',
  'csv',
  'tsv',
  'numbers',
  // presentations
  'pptx',
  'pptm',
  'ppsx',
  'ppsm',
  'potx',
  'potm',
  'odp',
  'otp',
  'ppt',
  'pps',
  'pot',
  'key',
  // PDF and page descriptions
  'pdf',
  'djvu',
  'oxps',
  'xps',
  'ofd',
  // diagrams
  'vsdx',
  'vsdm',
  'vssx',
  'vssm',
  'vstx',
  'vstm',
])

export const canOpenInOffice = (entity) => {
  if (!entity || entity.is_folder) return false
  const name = (entity.file_name || '').toLowerCase()
  const dot = name.lastIndexOf('.')
  if (dot < 0) return false
  return OFFICE_EXTENSIONS.has(name.slice(dot + 1))
}

// mammoth reads .docx only. Legacy .doc is a binary format it rejects, so no
// button is offered for it rather than a button that always fails.
export const canOpenInWriter = (entity) => {
  if (!entity || entity.is_folder) return false
  if (entity.content_doctype === 'Writer Document') return false
  const name = (entity.file_name || '').toLowerCase()
  const mime = (entity.mime_type || '').toLowerCase()
  return (
    name.endsWith('.docx') ||
    mime ===
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
  )
}

// A file that was imported before reopens that same document. Importing again
// would produce a second copy every time the button is pressed.
async function findImported(fileId) {
  try {
    const res = await fetch(
      '/api/method/suite.writer.api.links.find_imported_document?source_file=' +
        encodeURIComponent(fileId),
    )
    if (!res.ok) return null
    return (await res.json()).message || null
  } catch (e) {
    console.warn('Could not check for an existing Writer copy:', e)
    return null
  }
}

export async function openInWriter(entity, router) {
  const existing = await findImported(entity.name)
  if (existing) {
    await router.push({ name: 'writer-document', params: { id: existing } })
    return
  }

  const title =
    (entity.file_name || '').replace(/\.docx$/i, '').trim() || 'Untitled'
  try {
    const file = await createDocument.submit({ title })
    await router.push({
      name: 'writer-document',
      params: { id: file.name },
      query: { importFrom: entity.name, importName: entity.file_name },
    })
  } catch (e) {
    console.error(e)
    toast.error('Could not create a document in Writer.')
  }
}
