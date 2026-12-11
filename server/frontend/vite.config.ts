import fs from 'fs'
import path from 'path'

import vue from '@vitejs/plugin-vue'
import frappeui from 'frappe-ui/vite'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

// Local frappe-ui work: when the submodule is checked out, public component
// imports resolve to its source instead of the pinned package, so edits show up
// without a publish/reinstall. Same wiring as the mail app.
//
// The find is anchored so ONLY the bare specifier is rewritten — `frappe-ui/vite`,
// `frappe-ui/tailwind` and `frappe-ui/style.css` must keep resolving through node
// (a bare-prefix alias would break the vite plugin and the Tailwind preset).
//
// Note this covers the Vite door only: tailwind.config.js loads the preset through
// node and globs `node_modules/frappe-ui/src`, so with the submodule ahead of the
// pin, components come from the checkout while tokens come from the package. Run
// `yarn dev:frappe-ui` to point node at the checkout too and keep them in step.
const frappeUIPath = path.resolve(__dirname, '../frappe-ui/src/index.ts')
const frappeUIExperimentalPath = path.resolve(__dirname, '../frappe-ui/experimental.ts')

/**
 * Vite keeps every previously emitted hashed file in outDir (emptyOutDir:false
 * makes each deploy a cheap copy). Over time that tarball carried the removed
 * native editors and every older router chunk. Clear just the generated asset
 * directory before a build: pdfcraft/, pwa/ and sw.js come from other steps
 * and must survive.
 */
const cleanGeneratedAssets = () => ({
  name: 'clean-generated-assets',
  apply: 'build' as const,
  buildStart() {
    fs.rmSync(path.resolve(__dirname, '../suite/public/frontend/assets'), {
      recursive: true,
      force: true,
    })
  },
})

const emitSlidesServiceWorker = () => ({
  name: 'slides-service-worker',
  apply: 'build' as const,
  writeBundle() {
    const swSource = path.resolve(__dirname, 'src/apps/slides/service-worker.js')
    const swOutput = path.resolve(__dirname, '../suite/www/service-worker.js')
    fs.mkdirSync(path.dirname(swOutput), { recursive: true })
    fs.copyFileSync(swSource, swOutput)
  },
})

/**
 * Register the worker from the shell itself with a versioned URL. A cached
 * shell holding old JS cannot update its own registration; this line can,
 * so a release reaches an already-installed phone WebView.
 */
// Deterministic worker version: the release identity, never a clock read.
// `Date.now()` here changed suite.html on every build, which invalidated the
// image COPY layer downstream of it and made warm rebuilds as slow as cold.
const workerVersion = String(
  (globalThis as any).process?.env?.GITHUB_SHA || '',
).slice(0, 7) || 'dev'

const injectWorkerVersion = () => ({
  name: 'inject-suite-worker-version',
  apply: 'build' as const,
  writeBundle() {
    const shell = path.resolve(__dirname, '../suite/www/suite.html')
    if (!fs.existsSync(shell)) return
    const text = fs.readFileSync(shell, 'utf-8')
    const tag = `<script>
      if ('serviceWorker' in navigator) {
        navigator.serviceWorker.register('/service-worker.js?v=${workerVersion}', { updateViaCache: 'none' })
          .catch(function () {})
      }
    </script>`
    if (text.includes("serviceWorker.register('/service-worker.js?v=")) return
    fs.writeFileSync(shell, text.replace('    <script type="module"', `    ${tag}\n    <script type="module"`), 'utf-8')
  },
})

/** Serve suite/public/noise-suppression at /noise-suppression in Vite dev (not via publicDir — that would re-emit 17MB into the SPA build). */
const serveNoiseSuppressionAssets = () => {
  const noiseDir = path.resolve(__dirname, '../suite/public/noise-suppression')
  return {
    name: 'serve-noise-suppression-assets',
    apply: 'serve' as const,
    configureServer(server: { middlewares: { use: (path: string, fn: (req: any, res: any, next: () => void) => void) => void } }) {
      server.middlewares.use('/noise-suppression', (req, res, next) => {
        const rel = (req.url || '/').split('?')[0].replace(/^\//, '') || 'audio-worklet-processor.js'
        const filePath = path.resolve(noiseDir, rel)
        // Directory containment (not string prefix): avoid
        // /noise-suppression/../noise-suppression-sibling/secret.js escapes.
        const relative = path.relative(noiseDir, filePath)
        if (
          relative.startsWith('..') ||
          path.isAbsolute(relative) ||
          !fs.existsSync(filePath)
        ) {
          next()
          return
        }
        res.statusCode = 200
        res.setHeader('Content-Type', 'text/javascript')
        res.setHeader('Cache-Control', 'no-cache')
        fs.createReadStream(filePath).pipe(res)
      })
    },
  }
}

const benchRoot = path.resolve(__dirname, '../../..')
const commonSiteConfigPath = path.join(benchRoot, 'sites/common_site_config.json')
// Allow static tooling to load this config in a standalone checkout/worktree.
const commonSiteConfig = fs.existsSync(commonSiteConfigPath)
  ? JSON.parse(fs.readFileSync(commonSiteConfigPath, 'utf-8'))
  : {}
// No site host is baked into the artifact: the server injects window.site_name
// and window.__HO_RUNTIME__ at boot (T0.3). Dev-only fallback is the current
// browser host, not a fixed name.
const defaultSite = commonSiteConfig.default_site || ''
const webserverPort = commonSiteConfig.webserver_port || 8000
const frappeBackendUrl = `http://${defaultSite || 'localhost'}:${webserverPort}`

// https://vite.dev/config/
export default defineConfig(({ mode }) => ({
  define: {
    __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: 'false',
    __SITE_NAME__: JSON.stringify(defaultSite),
    // Cache revocation key: the release/version, never a tenant id.
    __RELEASE_VERSION__: JSON.stringify(
      String((globalThis as any).process?.env?.GITHUB_SHA || '').slice(0, 7) || 'dev',
    ),
    __SOCKETIO_PORT__: JSON.stringify(commonSiteConfig.socketio_port || 9000),
    // Which build the browser is running. Shown in Settings, so "the update is
    // not showing up" can be answered with a version instead of a guess.
    'import.meta.env.VITE_BUILD_ID': JSON.stringify(
      String((globalThis as any).process?.env?.GITHUB_SHA || '').slice(0, 7) || 'dev',
    ),
  },
  // Served by Frappe at /assets/suite/frontend/ (build output lands in
  // ../suite/public/frontend -> exposed as /assets/suite/frontend).
  base: mode === 'production' ? '/assets/suite/frontend/' : '/',
  plugins: [
    // Noise-suppression worklet lives under suite/public/noise-suppression
    // (see scripts/copy-noise-suppression-assets.mjs + src/shims/...).
    // Do not reintroduce @workadventure/noise-suppression/vite — that path
    // re-pulls the processor into the Rollup graph via import.meta.url.
    serveNoiseSuppressionAssets(),
    cleanGeneratedAssets(),
    frappeui({
      // frappe-ui/vite wires the dev proxy to the local bench, injects the
      // CSRF/boot data, and emits the Jinja-templated index html.
      frappeProxy: true,
      lucideIcons: true,
      jinjaBootData: true,
      buildConfig: {
        outDir: '../suite/public/frontend',
        baseUrl: '/assets/suite/frontend/',
        indexHtmlPath: '../suite/www/suite.html',
        // Left in place between builds: chunk names are content-hashed, so an
        // incremental deploy copies only what changed and browsers keep every
        // unchanged chunk cached. cleanGeneratedAssets() clears the stale
        // hashed files in assets/ before the build instead of wiping outDir,
        // which would also remove pdfcraft/ and pwa/.
        emptyOutDir: false,
        // 966 files with ~966 maps doubled the peak memory on a 12 GB host
        // and took the site down. Production does not serve them anyway.
        sourcemap: false,
      },
    }),
    vue(),
    emitSlidesServiceWorker(),
    // Must run after frappeui writes suite.html.
    injectWorkerVersion(),
    // Bundles mail's Firebase Cloud Messaging service worker (src/apps/mail/sw.ts)
    // into sw.js at the build root -> served at /assets/suite/frontend/sw.js, which
    // MailLayout.registerServiceWorker() registers. Scoped to FCM only: precaching
    // is disabled (injectionPoint: undefined). Registration is manual
    // (injectRegister: null).
    // `manifest: false`: the webmanifest is NOT generated here. All seven apps
    // share one HTML shell, so a <link rel="manifest"> injected into <head> at
    // build time would offer the install from every app, phone layout or not.
    // It lives at public/pwa/suite/ instead and is linked at runtime only
    // while the route is inside an installable app (see router/index.ts
    // setPwaTags).
    VitePWA({
      strategies: 'injectManifest',
      srcDir: 'src/apps/mail',
      filename: 'sw.ts',
      injectRegister: null,
      injectManifest: {
        injectionPoint: undefined,
      },
      manifest: false,
      devOptions: {
        // Serves the dev SW stub so installability is testable locally. The FCM
        // SW itself stays build-only: registration targets the
        // production-absolute path, which the dev server never has.
        enabled: true,
        type: 'module',
      },
    }),
  ],
  resolve: {
    alias: [
      { find: '@', replacement: path.resolve(__dirname, 'src') },
      {
        find: 'tailwind.config.js',
        replacement: path.resolve(__dirname, 'tailwind.config.js'),
      },
      ...(fs.existsSync(frappeUIPath)
        ? [
            { find: /^frappe-ui$/, replacement: frappeUIPath },
            { find: /^frappe-ui\/experimental$/, replacement: frappeUIExperimentalPath },
          ]
        : []),
    ],
    // Keep single ProseMirror / reka-ui / vue singletons across the editors
    // that still use Tiptap (mail, forms) — see _resolved.json. Yjs/Hocuspocus
    // were removed with the native editors; the WASM engines use opendoc-share.
    // @vueuse/core must NOT be deduped: frappe-ui needs v10 while reka-ui
    // ships with its own nested v14, and collapsing them onto one copy breaks
    // reka-ui (e.g. TabsIndicator's useResizeObserver call under vueuse 10).
    dedupe: [
      'vue',
      'vue-router',
      '@tiptap/pm',
      // The frappe-ui submodule's editor imports @tiptap/pm/* subpaths directly;
      // without deduping each one, its copy of prosemirror-tables registers the
      // 'cell' selection JSON ID a second time and the app dies at boot with
      // "Duplicate use of selection JSON ID cell".
      '@tiptap/pm/model',
      '@tiptap/pm/state',
      '@tiptap/pm/tables',
      '@tiptap/pm/view',
      'prosemirror-state',
      'prosemirror-view',
      'prosemirror-model',
      'prosemirror-tables',
      'reka-ui',
    ],
  },
  build: {
    // outDir/baseUrl/indexHtmlPath are owned by frappeui buildConfig above.
    sourcemap: false,
    target: 'esnext',
    commonjsOptions: {
      include: [/tailwind.config.js/, /node_modules/],
    },
  },
  server: {
    port: 8085,
    allowedHosts: [defaultSite, 'suite.localhost'],
    fs: {
      // Allow the bench + frappe-ui source paths used by the dev proxy/build.
      allow: ['..', 'node_modules', '../../..', '../frappe-ui'],
    },
  },
  optimizeDeps: {
    include: [
      'debug',
      // Imported from @iframe-resizer/vue's raw .vue source, which is never pre-bundled, so
      // left alone Vite resolves it through its `browser` field to a UMD build that has no
      // default export, and the page fails to load.
      '@iframe-resizer/core',
      // Legacy frappe-ui FeatherIcon imports the CommonJS package as a default;
      // pre-bundle it so Vite provides the interop instead of serving raw CJS as ESM.
      'feather-icons',
      'frappe-ui > lowlight',
      'tailwind.config.js',
      // Pre-bundle these so the aliased frappe-ui source and the app share ONE
      // instance. Vite serves bare imports from a linked/aliased dep raw, while
      // node_modules importers get the optimized chunk — two copies otherwise.
      '@tiptap/pm/model',
      '@tiptap/pm/state',
      '@tiptap/pm/tables',
      '@tiptap/pm/view',
    ],
    exclude: mode === 'production' ? [] : ['frappe-ui'],
  },
}))
