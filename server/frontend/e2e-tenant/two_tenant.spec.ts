import { expect, test } from '@playwright/test'

// T0.7: two tenants on the SAME built artifact, reached through hosts-file DNS.
// Each origin reads its own site's public_config; branding and tenant_id must
// never leak between them.
const API = process.env.HO_API_BASE || 'http://127.0.0.1:8000'
const SITE_A = process.env.HO_SITE_A || 'ta.t07.internal'
const SITE_B = process.env.HO_SITE_B || 'tb.t07.internal'
const HOST_A = process.env.HO_HOST_A || 'a.t07.test'
const HOST_B = process.env.HO_HOST_B || 'b.t07.test'

async function config(site: string) {
  const res = await fetch(`${API}/api/method/ho_tenant.api.public_config`, {
    headers: { 'X-Frappe-Site-Name': site },
  })
  expect(res.ok).toBeTruthy()
  return (await res.json()).message as Record<string, any>
}

test('two tenant origins share one artifact with separate branding and config', async ({ browser }) => {
  const cfgA = await config(SITE_A)
  const cfgB = await config(SITE_B)
  expect(cfgA.tenant_name).not.toBe(cfgB.tenant_name)
  expect(cfgA.branding?.product_name).toBeTruthy()
  expect(cfgB.branding?.product_name).toBeTruthy()
  expect(cfgA.branding?.product_name).not.toBe(cfgB.branding?.product_name)
  expect(JSON.stringify(cfgA)).not.toContain(cfgB.branding?.product_name || '\0')
  expect(JSON.stringify(cfgB)).not.toContain(cfgA.branding?.product_name || '\0')

  for (const [host, site, expected] of [
    [HOST_A, SITE_A, cfgA.branding?.product_name],
    [HOST_B, SITE_B, cfgB.branding?.product_name],
  ]) {
    const context = await browser.newContext()
    const page = await context.newPage()
    await page.route('**/api/method/ho_tenant.api.public_config*', async (route) => {
      const response = await fetch(`${API}/api/method/ho_tenant.api.public_config`, {
        headers: { 'X-Frappe-Site-Name': site },
      })
      await route.fulfill({ status: response.status, contentType: 'application/json', body: await response.text() })
    })
    await page.goto(`http://${host}:4173/suite`, { waitUntil: 'domcontentloaded' })
    await expect.poll(() => page.title(), { timeout: 30_000 }).toBe(expected)
    await context.close()
  }
})
