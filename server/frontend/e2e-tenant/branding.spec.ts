import { expect, test } from '@playwright/test'
import { createHmac } from 'node:crypto'

// T0.3 acceptance: changing branding through apply_config changes the UI after
// a reload with NO rebuild. The same built bundle is served for both loads;
// only the site's stored configuration changes.
const API = process.env.HO_API_BASE || 'http://127.0.0.1:8000'
const SITE = process.env.HO_SITE || 't0test.internal'
const TENANT = process.env.HO_TENANT_ID || 't_test12345678'
const BASE_SECRET = process.env.HO_SECRET || 't0-verify-secret'
const HOST = 'a.localtest.me'

let version = Math.floor(Date.now() / 1000)

const SPA_ORIGIN = `http://${HOST}:4173`

/** The hashed entry chunk the served bundle references. */
async function entryChunk(): Promise<string> {
  const html = await (await fetch(`${SPA_ORIGIN}/suite`)).text()
  const entry = html.match(/index-[A-Za-z0-9_-]+\.js/)?.[0]
  if (!entry) throw new Error('no entry chunk in the served shell')
  return entry
}

function tenantSecret(): string {
  return createHmac('sha256', BASE_SECRET).update(TENANT).digest('hex')
}

async function applyBranding(branding: Record<string, string>): Promise<void> {
  version += 1
  const body = JSON.stringify({
    tenant_id: TENANT,
    timestamp: Math.floor(Date.now() / 1000),
    config_version: version,
    branding,
  })
  const signature = createHmac('sha256', tenantSecret()).update(body).digest('hex')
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
  const before = await entryChunk()
  await page.goto(`${SPA_ORIGIN}/suite`, { waitUntil: 'domcontentloaded' })
  await expect.poll(() => page.title(), { timeout: 30_000 }).toBe('Brand A')

  await applyBranding({ product_name: 'Brand B', primary: '#445566' })
  await page.reload({ waitUntil: 'domcontentloaded' })
  await expect.poll(() => page.title(), { timeout: 30_000 }).toBe('Brand B')

  // No rebuild: the served bundle hash is unchanged by the config change.
  const after = await entryChunk()
  expect(after).toBe(before)
  const primary = await page.evaluate(() =>
    document.documentElement.style.getPropertyValue('--ho-brand-primary'),
  )
  expect(primary).toBe('#445566')
  await context.close()
})
