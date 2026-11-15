/**
 * Editor host contract.
 *
 * Every high-fidelity editor (Casual Docs DOCX, Casual Sheets, Casual Slides,
 * BlockSuite canvas) is compiled into its own ESM bundle and mounted through
 * this one interface. The Suite shell keeps navigation, identity, theme and
 * permissions; the editor only receives a scoped session and a transport.
 *
 * The editor bundle must never read Frappe cookies or call Frappe directly:
 * all storage goes through `EditorTransport`, implemented by the Vue host.
 */

export type EditorResourceType = 'Writer Document' | 'Sheet' | 'File' | 'Presentation'

export type EditorMode = 'edit' | 'view' | 'comment'

export interface HostSession {
  /** DocType backing this editor, so the API can authorize the record. */
  resourceType: EditorResourceType
  /** Document or File name inside Frappe. */
  resourceId: string
  /** Frappe revision used for optimistic concurrency. */
  revision: string
  mode: EditorMode
  theme: 'light' | 'dark' | 'system'
  locale: string
  /** Display name, for the editor's own title bar. */
  title: string
}

export interface EditorTransport {
  /** Raw document bytes, fetched by the host with the user's session. */
  read(): Promise<ArrayBuffer>
  /** Persist new bytes; resolves with the new revision/hash. */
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

export interface MountedEditor {
  /** Persist pending changes. Resolves with the new revision. */
  save?(): Promise<string | void>
  /** Release DOM, listeners, workers and object URLs. */
  dispose(): void | Promise<void>
}

/**
 * What a bundle exports as `mount`. Bundles receive one options object so new
 * capabilities can be added without breaking every editor at once.
 */
export interface EditorMountOptions {
  container: HTMLElement
  session: HostSession
  transport: EditorTransport
  emit: (event: EditorEvent) => void
}

export type EditorMount = (options: EditorMountOptions) => Promise<MountedEditor>

/** The host's handle on a mounted editor. Savable and disposable. */
export interface EditorHandle {
  save?: () => Promise<string | void>
  dispose: () => Promise<void>
}

/**
 * Mounts an editor and returns an idempotent handle.
 * Disposal clears the container even when the editor's own dispose throws.
 */
export async function mountEditor(
  container: HTMLElement,
  session: HostSession,
  transport: EditorTransport,
  mount: EditorMount,
  emit: (event: EditorEvent) => void = () => {},
): Promise<EditorHandle> {
  let disposed = false
  let mounted: MountedEditor | null = null

  try {
    mounted = await mount({ container, session, transport, emit })
  } catch (error) {
    container.replaceChildren()
    throw error
  }

  const instance = mounted
  return {
    save: instance.save ? () => instance.save!() : undefined,
    dispose: async () => {
      if (disposed) return
      disposed = true
      try {
        await instance.dispose()
      } finally {
        container.replaceChildren()
      }
    },
  }
}
