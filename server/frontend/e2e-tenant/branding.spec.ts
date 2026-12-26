import { expect, test } from '@playwright/test'
import { createHmac } from 'node:crypto'

// T0.3 acceptance: changing branding through apply_config changes the UI after
// a reload with NO rebuild. The same built bundle is served for both loads;
// only the site's stored configuration changes.
const API = process.env.HO_API_BASE || 'http://127.0.0.1:8000'
const SITE = process.env.HO_SITE || 't0test.internal'
const TENANT = process.env.HO_TENANT_ID || 't_test12345678'
const BASE_SECRET = process.env.HO_SECRET || 't0-verify-secret'
const HOST = process.env.HO_HOST || 'a.localtest.me'

let version = Math.floor(Date.now() / 1000)

const SPA_ORIGIN = `http://${HOST}:4173`

/** The hashed entry chunk the served bundle references. */
async function entryChunk(): Promise<string> {
  const html = await (await fetch(`${SPA_ORIGIN}/suite`)).text()
  const entry = html.match(/index-[A-Za-z0-9_-]+\.js/)?.[0]
  if (!entry) throw new Error('no entry chunk in the served shell')
  return entry
}

async function applyBranding(branding: Record<string, string>): Promise<void> {
  version += 1
  const body = JSON.stringify({
    tenant_id: TENANT,
    timestamp: Math.floor(Date.now() / 1000),
    config_version: version,
    branding,
  })
  const signature = createHmac('sha256', BASE_SECRET).update(body).digest('hex')
  const response = await fetch(`${API}/api/method/ho_tenant.api.apply_config`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-HO-Signature': signature,
      'X-Frappe-Site-Name': SITE,
    },
    body,
  })
  expect(response.ok, `apply_config ${await response.text()}`).toBeTruthy()
}

test('a branding change shows after reload with no rebuild', async ({ browser }) => {
  const context = await browser.newContext()
  const page = await context.newPage()
  // Diagnostics: a blank title means the SPA never booted, so keep the reason.
  const events: string[] = []
  page.on('console', (message) => events.push(`console.${message.type()}: ${message.text()}`))
  page.on('pageerror', (error) => events.push(`pageerror: ${error.message}`))
  page.on('requestfailed', (request) =>
    events.push(`requestfailed: ${request.url()} ${request.failure()?.errorText ?? ''}`),
  )
  async function titleWithDiagnostics(expected: string) {
    try {
      await expect.poll(() => page.title(), { timeout: 30_000 }).toBe(expected)
    } catch (error) {
      const shell = await (await fetch(`${SPA_ORIGIN}/suite`)).text()
      const entry = shell.match(/src="([^"]+index-[A-Za-z0-9_-]+\.js)"/)?.[1]
      const entryStatus = entry ? (await fetch(`${SPA_ORIGIN}${entry}`)).status : 'no entry'
      console.log(`--- title diagnostics (expected ${expected}) ---`)
      console.log(`actual title: ${JSON.stringify(await page.title())}`)
      console.log(`shell head: ${shell.slice(0, 800)}`)
      console.log(`entry ${entry}: HTTP ${entryStatus}`)
      console.log(events.join('\n'))
      throw error
    }
  }
  // The SPA calls its own origin; proxy that call to the real bench (Node
  // fetch avoids browser CORS rules).
  await page.route('**/api/method/ho_tenant.api.public_config*', async (route) => {
    const response = await fetch(`${API}/api/method/ho_tenant.api.public_config`, {
      headers: { 'X-Frappe-Site-Name': SITE },
    })
    await route.fulfill({
      status: response.status,
      contentType: 'application/json',
      body: await response.text(),
    })
  })

  await applyBranding({ product_name: 'Brand A', primary: '#112233' })
  // The shell must carry a title before any JS runs; an empty one would make
  // the poll below ambiguous between "not booted" and "branding not applied".
  const shellTitle = (await (await fetch(`${SPA_ORIGIN}/suite`)).text()).match(
    /<title>([^<]*)<\/title>/,
  )?.[1]
  expect(shellTitle, 'served shell has a <title>').toBeTruthy()
  const before = await entryChunk()
  await page.goto(`${SPA_ORIGIN}/suite`, { waitUntil: 'domcontentloaded' })
  await titleWithDiagnostics('Brand A')

  await applyBranding({ product_name: 'Brand B', primary: '#445566' })
  await page.reload({ waitUntil: 'domcontentloaded' })
  await titleWithDiagnostics('Brand B')

  // No rebuild: the served bundle hash is unchanged by the config change.
  const after = await entryChunk()
  expect(after).toBe(before)
  const primary = await page.evaluate(() =>
    document.documentElement.style.getPropertyValue('--ho-brand-primary'),
  )
  expect(primary).toBe('#445566')
  await context.close()
})
