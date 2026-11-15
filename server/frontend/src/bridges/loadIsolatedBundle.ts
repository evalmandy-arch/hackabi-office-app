/**
 * Loads an isolated editor bundle at runtime.
 *
 * Editor bundles are built separately (React 19 / Univer forks) and emitted
 * under `/assets/suite/unified/<id>/`. Importing them into the Suite bundle
 * would mix dependency graphs, so they are fetched as ESM at runtime and
 * mounted through the `EditorHost` contract.
 */

import type { EditorMount } from './editorHost'

export interface BundleManifest {
  /** Module that exports `mount`. Site-relative, e.g. `/assets/suite/unified/docx/editor.js`. */
  entry: string
  /** Optional stylesheet emitted next to the entry. */
  css?: string
}

export interface EditorBundle {
  mount: EditorMount
}

const loaded = new Map<string, Promise<EditorBundle>>()
const styles = new Set<string>()

export class EditorBundleError extends Error {
  constructor(
    message: string,
    readonly bundleEntry: string,
    options?: { cause?: unknown },
  ) {
    super(message, options)
    this.name = 'EditorBundleError'
  }
}

function injectStylesheet(href: string): void {
  if (styles.has(href)) return
  const link = document.createElement('link')
  link.rel = 'stylesheet'
  link.href = href
  link.dataset.editorBundle = href
  document.head.append(link)
  styles.add(href)
}

export function loadEditorBundle(manifest: BundleManifest): Promise<EditorBundle> {
  const cached = loaded.get(manifest.entry)
  if (cached) return cached

  const pending = (async () => {
    if (manifest.css) injectStylesheet(manifest.css)
    const module = (await import(/* @vite-ignore */ manifest.entry)) as Partial<EditorBundle>
    if (typeof module.mount !== 'function') {
      throw new EditorBundleError(
        `Editor bundle ${manifest.entry} does not export mount()`,
        manifest.entry,
      )
    }
    return module as EditorBundle
  })().catch((error) => {
    loaded.delete(manifest.entry)
    throw error instanceof EditorBundleError
      ? error
      : new EditorBundleError(
          `Failed to load editor bundle ${manifest.entry}`,
          manifest.entry,
          { cause: error },
        )
  })

  loaded.set(manifest.entry, pending)
  return pending
}
