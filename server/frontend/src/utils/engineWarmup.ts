/**
 * Warm the WASM engines while the user is still in the launcher. The first
 * editor open then starts from the browser/service-worker cache instead of a
 * cold 10-20 MB download, so the engine appears almost immediately.
 *
 * Best effort only: warmup must never delay or break the shell. A missing
 * file, offline device or old browser just skips that engine.
 */
const ENGINES = [
  { root: '/assets/suite/unified/opendoc', wasm: 'pkg/casual_doc_wasm_bg.wasm' },
  { root: '/assets/suite/unified/pptx', wasm: 'pkg/casual_slide_wasm_bg.wasm' },
  { root: '/assets/suite/unified/xlsx', wasm: 'pkg/casual_calc_wasm_bg.wasm' },
]

function warmOne(root: string, wasm: string): void {
  void fetch(`${root}/current.json`, { cache: 'no-store', credentials: 'same-origin' })
    .then((response) => (response.ok ? response.json() : null))
    .then((manifest: { build?: unknown } | null) => {
      const build = manifest && typeof manifest.build === 'string' && /^[0-9a-z]{6,64}$/i.test(manifest.build)
        ? manifest.build
        : ''
      if (!build) return
      // Fetch, do not execute: this only primes the HTTP cache. The engine
      // itself loads the same URLs when the user opens it.
      void fetch(`${root}/${build}/editor.html`, { cache: 'force-cache', credentials: 'same-origin' }).catch(() => {})
      void fetch(`${root}/${build}/${wasm}`, { cache: 'force-cache', credentials: 'same-origin' }).catch(() => {})
    })
    .catch(() => {})
}

export function warmEngines(): void {
  // Opt-in only: prefetching ~100 MB of WASM on first paint slows down every
  // new account. Editors load their own engine on demand.
  if (!(window as unknown as { __HO_RUNTIME__?: { warmEngines?: boolean } }).__HO_RUNTIME__?.warmEngines) return
  const run = () => ENGINES.forEach(({ root, wasm }) => warmOne(root, wasm))
  if (typeof window.requestIdleCallback === 'function') {
    window.requestIdleCallback(run, { timeout: 4_000 })
  } else {
    window.setTimeout(run, 1_500)
  }
}
