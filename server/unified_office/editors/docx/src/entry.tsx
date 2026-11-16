import { createElement, createRef } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { DocxEditor, type DocxEditorRef } from '@casualoffice/docs'
import '@casualoffice/docs/styles.css'

/**
 * Host bundle entry for the Suite Writer.
 *
 * The Vue shell loads this module through `loadIsolatedBundle()` and calls
 * `mount()` with a container, a session and a transport. Everything about
 * Frappe (cookies, CSRF, permissions) stays on the Vue side: this bundle only
 * sees bytes in and bytes out.
 */

export interface HostSession {
  resourceType: string
  resourceId: string
  revision: string
  mode: 'edit' | 'view' | 'comment'
  theme: 'light' | 'dark' | 'system'
  locale: string
  title: string
}

export interface EditorTransport {
  read(): Promise<ArrayBuffer>
  write(
    bytes: Uint8Array,
    meta: { revision: string | null },
  ): Promise<{ revision: string; contentHash?: string }>
}

export type EditorEvent =
  | { type: 'ready' }
  | { type: 'dirty'; dirty: boolean }
  | { type: 'saved'; revision: string }
  | { type: 'error'; message: string }

export interface MountOptions {
  container: HTMLElement
  session: HostSession
  transport: EditorTransport
  emit: (event: EditorEvent) => void
}

export interface MountedEditor {
  save(): Promise<string | void>
  dispose(): void
}

export async function mount({
  container,
  session,
  transport,
  emit,
}: MountOptions): Promise<MountedEditor> {
  const documentBuffer = await transport.read()
  const editorRef = createRef<DocxEditorRef>()
  let revision = session.revision
  let root: Root | null = null
  let disposed = false

  const reportError = (error: unknown): void => {
    emit({
      type: 'error',
      message: error instanceof Error ? error.message : String(error),
    })
  }

  /**
   * One write at a time, never two.
   *
   * `editorRef.current.save()` does not only return the bytes: it also invokes
   * the `onSave` prop, so a single click produced two identical uploads with
   * the same expected revision. The second could only ever be refused (stale
   * hash) or, worse, race the first. Sharing one in-flight promise collapses
   * both paths — toolbar, Cmd/Ctrl+S and the host's Save button — into one
   * request.
   */
  let inflight: Promise<string | void> | null = null

  const persist = (fromEditor?: ArrayBuffer): Promise<string | void> => {
    if (disposed) return Promise.resolve()
    if (inflight) return inflight

    inflight = (async () => {
      let bytes: ArrayBuffer | null | undefined = fromEditor
      if (!bytes) {
        try {
          bytes = await editorRef.current?.save()
        } catch (error) {
          reportError(error)
          throw error
        }
      }
      if (!bytes || bytes.byteLength === 0) {
        throw new Error('The editor produced an empty document')
      }
      const result = await transport.write(new Uint8Array(bytes), { revision: revision || null })
      revision = result.revision
      emit({ type: 'saved', revision })
      return revision
    })().finally(() => {
      inflight = null
    })

    return inflight
  }

  const element = createElement(DocxEditor, {
    ref: editorRef,
    documentBuffer,
    documentName: session.title,
    showToolbar: true,
    showRuler: true,
    showZoomControl: true,
    readOnly: session.mode !== 'edit',
    onSave: (buffer: ArrayBuffer) => {
      // DocxEditor fires this for Cmd/Ctrl+S and its own Save button.
      persist(buffer).catch(reportError)
    },
    onChange: () => emit({ type: 'dirty', dirty: true }),
    onEditorViewReady: () => emit({ type: 'ready' }),
    onError: reportError,
  })

  try {
    root = createRoot(container)
    root.render(element)
  } catch (error) {
    container.replaceChildren()
    throw error
  }

  return {
    save: () => persist(),
    dispose() {
      if (disposed) return
      disposed = true
      root?.unmount()
      root = null
      container.replaceChildren()
    },
  }
}
