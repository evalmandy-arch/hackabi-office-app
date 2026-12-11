// Fails the release if the deployable artifact cannot serve every asset the
// shell names, or if the service worker that clears stale caches is missing.
// Run by spa.yml after staging, before the artifact is published.
import { existsSync, readFileSync } from 'node:fs'
import { join, resolve } from 'node:path'

const stage = resolve(process.argv[2] || 'server/dist-suite')
const shell = join(stage, 'suite.html')
const assets = join(stage, 'frontend', 'assets')
const worker = join(stage, 'service-worker.js')
const source = resolve('server/frontend/src/apps/slides/utils/slidesCaches.js')
const problems = []

for (const [path, label] of [[shell, 'suite.html'], [assets, 'frontend/assets'], [worker, 'service-worker.js']]) {
  if (!existsSync(path)) problems.push(`missing ${label}`)
}
if (problems.length) {
  console.error(problems.join('\n'))
  process.exit(1)
}

const html = readFileSync(shell, 'utf8')
const wanted = [...new Set([...html.matchAll(/assets\/([A-Za-z0-9._-]+\.(?:js|css|png|svg|woff2?|ico))/g)].map((m) => m[1]))]
const missing = wanted.filter((name) => !existsSync(join(assets, name)))
if (missing.length) problems.push(`shell references missing assets: ${missing.join(', ')}`)

const entry = html.match(/assets\/(index-[A-Za-z0-9_-]+\.js)/)?.[1]
if (!entry || !existsSync(join(assets, entry))) problems.push('entry chunk missing')

// The cache name is the revocation key. It must ship in the worker that is
// deployed with this shell, otherwise old cached routers survive the release.
const sourceText = existsSync(source) ? readFileSync(source, 'utf8') : ''
// Cache name is 'slides-assets-' + the injected release version; assert the
// prefix ships in the worker, not a fixed tenant/version literal.
const releaseVersioned = /ASSETS_CACHE_NAME\s*=\s*'slides-assets-'\s*\+\s*RELEASE/.test(sourceText)
if (!releaseVersioned) problems.push('cannot read release-versioned ASSETS_CACHE_NAME from source')
else if (!readFileSync(worker, 'utf8').includes('slides-assets-')) {
  problems.push('worker does not contain the release-versioned asset cache')
}
const cacheName = releaseVersioned ? 'slides-assets-<release>' : 'unknown'

if (problems.length) {
  console.error(problems.join('\n'))
  process.exit(1)
}
console.log(`artifact ok: ${wanted.length} shell assets, entry ${entry}, cache ${cacheName}`)
