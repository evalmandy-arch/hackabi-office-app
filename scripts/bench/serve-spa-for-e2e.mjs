#!/usr/bin/env node
// Minimal static server for the T0.2 network-isolation Playwright check.
// Serves the built SPA under the production asset prefix so relative URLs in
// the shell behave exactly as they do behind Frappe/nginx. Binds every
// interface because the browser reaches it through a hosts-file entry
// (a.localtest.me / b.localtest.me -> 127.0.0.1), never through public DNS.
import { createServer } from 'node:http'
import { readFile, stat } from 'node:fs/promises'
import { extname, join, normalize } from 'node:path'

const root = new URL('../../server/suite/public/frontend/', import.meta.url).pathname
const www = new URL('../../server/suite/www/', import.meta.url).pathname
const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2', '.mjs': 'text/javascript' }

// Tiny probe worker used to prove the recorder observes service-worker
// registrations; it never caches or fetches anything.
const PROBE_SW = `
self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()))
self.addEventListener('fetch', () => {})
`

// The built shell is a Jinja template that Frappe renders in production. This
// server has no Jinja, and stripping the tags still leaves broken inline
// scripts, so it serves a minimal shell instead: the real hashed entry chunk,
// a title and empty boot values. Enough to boot the SPA for the e2e checks.
let shellPromise
function spaShell() {
  shellPromise ??= readFile(join(root, 'index.html'), 'utf8').then((built) => {
    const entry = built.match(/src="([^"]*index-[A-Za-z0-9_-]+\.js)"/)?.[1]
    if (!entry) throw new Error('no entry chunk in the built shell')
    return `<!DOCTYPE html>
<html lang="en" data-theme-mode="light" data-theme="light">
  <head>
    <meta charset="UTF-8" />
    <title>Home Office</title>
  </head>
  <body>
    <div id="app" class="h-screen"></div>
    <div id="modals"></div>
    <div id="popovers"></div>
    <script>
      // Same boot globals Jinja would serve: a signed-in user (the router
      // reads the user_id cookie) and onboarding state, so no API is needed.
      document.cookie = 'user_id=Administrator; path=/'
      window.suite_is_onboarded = true
      window.suite_can_onboard = false
      window.suite_is_desk_admin = true
      window.suite_disabled_apps = []
      window.csrf_token = ''
      window.__HO_RUNTIME__ = {}
    </script>
    <script type="module" src="${entry}"></script>
  </body>
</html>
`
  })
  return shellPromise
}

async function send(res, file) {
  if (!(await stat(file)).isFile()) throw new Error('not a file')
  res.setHeader('Content-Type', types[extname(file)] || 'application/octet-stream')
  res.end(await readFile(file))
}

createServer(async (req, res) => {
  const url = new URL(req.url, 'http://localhost')
  let path = decodeURIComponent(url.pathname)
  try {
    if (path === '/probe-sw.js') {
      res.setHeader('Content-Type', 'text/javascript')
      return res.end(PROBE_SW)
    }
    if (path === '/service-worker.js') return await send(res, join(www, 'service-worker.js'))
    if (path.startsWith('/assets/suite/frontend/')) path = path.slice('/assets/suite/frontend'.length)
    if (path.startsWith('/files/')) { res.statusCode = 404; return res.end('not found') }
    if (path === '/' || path === '/suite' || !extname(path)) {
      // SPA fallback: every app route serves the same shell document.
      res.setHeader('Content-Type', 'text/html')
      return res.end(await spaShell())
    }
    await send(res, join(root, normalize(path).replace(/^(\.\.[/\\])+/, '')))
  } catch {
    res.statusCode = 404
    res.end('not found')
  }
}).listen(4173, '0.0.0.0', () => console.log('e2e SPA server on http://0.0.0.0:4173'))
