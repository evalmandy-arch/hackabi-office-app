import react from '@vitejs/plugin-react'
import { existsSync, mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { defineConfig, type Plugin } from 'vite'

/**
 * The Casual Docs design system ships its font faces as base64 `data:` URIs
 * inside its published CSS. Bundled as-is that produced a 3.4 MB stylesheet
 * that every document open had to download. Emit each font once as a real
 * file next to the bundle and point the CSS at it, so browsers cache fonts
 * and only fetch the faces the document actually uses.
 *
 * This runs in `closeBundle`, on the files already on disk, on purpose. The
 * first two attempts failed silently from `generateBundle`: Vite emits the
 * stylesheet from its own CSS plugin, and a normal-order plugin runs before
 * that asset exists, so the rewrite matched nothing and the 3.4 MB shipped
 * unchanged. Working on written files makes ordering irrelevant, and the
 * check at the end turns any future regex drift into a failed build.
 */
function externaliseDataFonts(): Plugin {
  const FONT_URL =
    /url\((['"]?)data:font\/([a-z0-9.+-]+)(?:;[^,)]*)?;base64,([A-Za-z0-9+/=]+)\1\)/gi

  return {
    name: 'externalise-data-fonts',
    apply: 'build',
    closeBundle() {
      const outDir = resolve(process.cwd(), '../../../suite/public/unified/docx')
      const stylesheet = join(outDir, 'editor.css')
      if (!existsSync(stylesheet)) {
        throw new Error(`externalise-data-fonts: no stylesheet at ${stylesheet}`)
      }

      const css = readFileSync(stylesheet, 'utf8')
      let fontCount = 0
      const rewritten = css.replace(FONT_URL, (_match, quote: string, ext: string, payload: string) => {
        const name = `assets/font-${fnv1a(payload)}.${ext}`
        const target = join(outDir, name)
        if (!existsSync(target)) {
          mkdirSync(join(outDir, 'assets'), { recursive: true })
          writeFileSync(target, Buffer.from(payload, 'base64'))
        }
        fontCount += 1
        return `url(${quote}./${name}${quote})`
      })

      writeFileSync(stylesheet, rewritten)

      if (rewritten.includes('data:font/')) {
        throw new Error(
          `externalise-data-fonts: inline font faces survived in editor.css ` +
            `(${fontCount} externalised). The upstream CSS no longer matches the ` +
            'font regex; a multi-MB stylesheet would ship unnoticed.',
        )
      }

      const fontFiles = readdirSync(join(outDir, 'assets')).filter((name) =>
        name.startsWith('font-'),
      )
      const bytes = statSync(stylesheet).size
      this.info?.(
        `externalised ${fontCount} font faces into ${fontFiles.length} files; ` +
          `editor.css is ${(bytes / 1024).toFixed(0)} KB`,
      )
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
