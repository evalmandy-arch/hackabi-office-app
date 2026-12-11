#!/usr/bin/env node
// Minimal static server for the T0.2 network-isolation Playwright check.
// Serves the built SPA under the production asset prefix so relative URLs in
// the shell behave exactly as they do behind Frappe/nginx.
import { createServer } from 'node:http'
import { readFile, stat } from 'node:fs/promises'
import { extname, join, normalize } from 'node:path'

const root = new URL('../../server/suite/public/frontend/', import.meta.url).pathname
const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2', '.mjs': 'text/javascript' }

createServer(async (req, res) => {
  const url = new URL(req.url, 'http://localhost')
  let path = decodeURIComponent(url.pathname)
  if (path.startsWith('/assets/suite/frontend/')) path = path.slice('/assets/suite/frontend'.length)
  if (path === '/' || path === '/suite') path = '/index.html'
  const file = join(root, normalize(path).replace(/^(\.\.[/\\])+/, ''))
  try {
    if (!(await stat(file)).isFile()) throw new Error('not a file')
    res.setHeader('Content-Type', types[extname(file)] || 'application/octet-stream')
    res.end(await readFile(file))
  } catch {
    res.statusCode = 404
    res.end('not found')
  }
}).listen(4173, '127.0.0.1', () => console.log('e2e SPA server on http://127.0.0.1:4173'))
