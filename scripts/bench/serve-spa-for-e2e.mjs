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
// server has no Jinja, so fill the known placeholders with neutral test values
// and drop anything left over: unrendered `{{ ... }}` inside inline scripts is a
// JavaScript syntax error and the SPA never boots.
function renderShell(html) {
  return html
    .replace(/\{\{\s*desk_theme[^}]*\}\}/g, 'light')
    .replace(/\{\{\s*csrf_token\s*\}\}/g, '')
    .replace(/\{\{\s*ho_runtime\s*\|\s*safe\s*\}\}/g, '{}')
    .replace(/\{\{[\s\S]*?\}\}/g, '')
    .replace(/\{%[\s\S]*?%\}/g, '')
}

async function send(res, file) {
  if (!(await stat(file)).isFile()) throw new Error('not a file')
  const type = types[extname(file)] || 'application/octet-stream'
  res.setHeader('Content-Type', type)
  const body = await readFile(file)
  res.end(type === 'text/html' ? renderShell(body.toString('utf8')) : body)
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
    let file = join(root, normalize(path).replace(/^(\.\.[/\\])+/, ''))
    if (path === '/' || path === '/suite' || !extname(path)) {
      // SPA fallback: every app route serves the same shell document.
      file = join(root, 'index.html')
    }
    await send(res, file)
  } catch {
    res.statusCode = 404
    res.end('not found')
  }
}).listen(4173, '0.0.0.0', () => console.log('e2e SPA server on http://0.0.0.0:4173'))
