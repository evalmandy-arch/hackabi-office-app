import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

/**
 * The Casual Docs design system ships its font faces as base64 `data:` URIs
 * inside its published CSS. Bundled as-is that produced a 3.4 MB stylesheet
 * that every document open had to download. Emit each font once as a real
 * file next to the bundle and point the CSS at it, so browsers cache fonts
 * and only fetch the faces the document actually uses.
 */
function externaliseDataFonts(): Plugin {
  return {
    name: 'externalise-data-fonts',
    apply: 'build',
    generateBundle(_options, bundle) {
      for (const file of Object.values(bundle)) {
        if (file.type !== 'asset' || !file.fileName.endsWith('.css')) continue
        if (typeof file.source !== 'string') continue

        const css = file.source.replace(
          /url\((['"]?)data:font\/([a-z0-9.+-]+)(?:;[^,)]*)?;base64,([A-Za-z0-9+/=]+)\1\)/gi,
          (_match, quote: string, ext: string, payload: string) => {
            const binary = atob(payload)
            const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0))
            const name = `assets/font-${fnv1a(payload)}.${ext}`
            if (!bundle[name]) {
              this.emitFile({ type: 'asset', fileName: name, source: bytes })
            }
            return `url(${quote}./${name}${quote})`
          },
        )

        file.source = css
      }
    },
  }
}

/** Stable short hash so a font keeps its filename between builds. */
function fnv1a(value: string): string {
  let hash = 0x811c9dc5
  for (let index = 0; index < value.length; index++) {
    hash ^= value.charCodeAt(index)
    hash = Math.imul(hash, 0x01000193) >>> 0
  }
  return hash.toString(16).padStart(8, '0')
}

/**
 * Builds the Casual Docs editor into ONE ESM module that the Suite Vue shell
 * loads at runtime. React 19 and ProseMirror stay inside this bundle, so the
 * Vue app never shares their dependency graph.
 *
 * Output: server/suite/public/unified/docx/{editor.js,editor.css,assets/*}
 */
export default defineConfig({
  plugins: [react(), externaliseDataFonts()],
  define: {
    'process.env.NODE_ENV': JSON.stringify('production'),
  },
  // Casual Docs ships `new Worker(new URL('./worker.mjs', import.meta.url))`
  // in its format-converter chunk. Vite's default worker output is iife,
  // which is illegal for a code-split library build.
  worker: { format: 'es' },
  build: {
    outDir: '../../../suite/public/unified/docx',
    emptyOutDir: true,
    target: 'es2022',
    cssCodeSplit: false,
    lib: {
      entry: 'src/entry.tsx',
      formats: ['es'],
      fileName: () => 'editor.js',
    },
    rollupOptions: {
      output: {
        assetFileNames: (asset) =>
          asset.name && asset.name.endsWith('.css') ? 'editor.css' : 'assets/[name][extname]',
      },
    },
  },
})
