import { expect, test, type BrowserContext, type Page } from '@playwright/test'

// One artifact must serve any tenant domain. The runner maps both names to
// 127.0.0.1 in /etc/hosts (see spa.yml): this is a hosts-file rule, never
// public DNS, so the test does not depend on localtest.me resolving.
const TENANT_HOSTS = ['a.localtest.me', 'b.localtest.me']

// 16 app routes x 2 hosts load the full shell many times; the default 60 s
// per-test limit is too short.
test.setTimeout(300_000)

// Every app in the launcher registry. Each route serves the same shell, so
// this proves each app entry point is free of foreign-origin requests.
const APP_PATHS = [
  '/suite',
  '/drive',
  '/pdf',
  '/mail',
  '/calendar',
  '/meet',
  '/writer',
  '/sheets',
  '/slides',
  '/forms',
  '/raven',
  '/g',
  '/ai/',
  '/sign',
  '/tymeslot',
  '/admin',
]

type Recorded = {
  foreign: string[]
  requests: number
  websockets: number
  serviceWorkers: number
  kinds: Set<string>
}

function record(
  context: BrowserContext,
  page: Page,
  allowedHosts: string[] = TENANT_HOSTS,
): Recorded {
  const recorded: Recorded = {
    foreign: [],
    requests: 0,
    websockets: 0,
    serviceWorkers: 0,
    kinds: new Set<string>(),
  }
  const check = (url: string, kind: string) => {
    let parsed: URL
    try {
      parsed = new URL(url)
    } catch {
      return
    }
    if (!['http:', 'https:', 'ws:', 'wss:'].includes(parsed.protocol)) return
    recorded.kinds.add(kind)
    if (!allowedHosts.includes(parsed.hostname)) recorded.foreign.push(`${kind} ${url}`)
  }
  page.on('request', (request) => {
    recorded.requests += 1
    check(request.url(), request.resourceType())
  })
  page.on('websocket', (socket) => {
    recorded.websockets += 1
    check(socket.url(), 'websocket')
  })
  context.on('serviceworker', (worker) => {
    recorded.serviceWorkers += 1
    check(worker.url(), 'serviceworker')
  })
  return recorded
}

for (const host of TENANT_HOSTS) {
  test(`${host}: every app loads with zero foreign requests`, async ({ browser }) => {
    const context = await browser.newContext()
    const page = await context.newPage()
    const recorded = record(context, page)

    for (const path of APP_PATHS) {
      const response = await page.goto(`http://${host}:4173${path}`, {
        waitUntil: 'domcontentloaded',
      })
      expect(response?.ok(), `${host}${path} status`).toBeTruthy()
    }

    expect(recorded.foreign, `foreign requests from ${host}`).toEqual([])
    expect(recorded.requests).toBeGreaterThan(0)
    await context.close()
  })
}

test('recorder observes fetches, websockets and service workers', async ({ browser }) => {
  const context = await browser.newContext()
  const page = await context.newPage()
  // Loopback is the secure context needed for a service worker; the websocket
  // probe targets a tenant host.
  const recorded = record(context, page, ['127.0.0.1', 'a.localtest.me'])
  await page.goto('http://127.0.0.1:4173/suite', { waitUntil: 'domcontentloaded' })

  await page.evaluate(async () => {
    await fetch('/assets/suite/frontend/index.html')
    new WebSocket('ws://a.localtest.me:4173/probe').addEventListener('error', () => {})
    try {
      await navigator.serviceWorker.register('/probe-sw.js')
      await navigator.serviceWorker.ready
    } catch {
      /* http://127.0.0.1 is a secure context, but a browser may still refuse */
    }
  })
  await page.waitForTimeout(1_500)

  expect(recorded.kinds.has('fetch')).toBeTruthy()
  expect(recorded.websockets).toBeGreaterThan(0)
  expect(recorded.serviceWorkers).toBeGreaterThan(0)
  expect(recorded.foreign).toEqual([])
  await context.close()
})

test('negative control: a foreign request is detected', async ({ browser }) => {
  const context = await browser.newContext()
  const page = await context.newPage()
  const recorded = record(context, page)
  await page.addInitScript(() => {
    // Deliberately violates the tenant boundary; DNS resolution is irrelevant
    // because the request event fires before any connection attempt.
    fetch('https://evil.example/probe').catch(() => {})
  })
  await page.goto('http://a.localtest.me:4173/suite', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(500)

  expect(recorded.foreign.length).toBeGreaterThan(0)
  expect(recorded.foreign.join('\n')).toContain('evil.example')
  await context.close()
})
