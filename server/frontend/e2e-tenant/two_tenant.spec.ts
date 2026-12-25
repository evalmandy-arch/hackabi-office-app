import { expect, test } from '@playwright/test'
import { createHmac } from 'node:crypto'

// T0.7: two tenants on the SAME built artifact, reached through hosts-file DNS.
// Each origin reads its own site's public_config; branding and tenant_name must
// never leak between them.
const API = process.env.HO_API_BASE || 'http://127.0.0.1:8000'
const SITE_A = process.env.HO_SITE_A || 'ta.t07.internal'
const SITE_B = process.env.HO_SITE_B || 'tb.t07.internal'
const HOST_A = process.env.HO_HOST_A || 'a.t07.test'
const HOST_B = process.env.HO_HOST_B || 'b.t07.test'
const TENANT_A = process.env.HO_TENANT_A || 't_07aaaaaaaaaa'
const TENANT_B = process.env.HO_TENANT_B || 't_07bbbbbbbbbb'
const SECRET_A = process.env.HO_SECRET_A || 't0-7-secret-a'
const SECRET_B = process.env.HO_SECRET_B || 't0-7-secret-b'
let version = Math.floor(Date.now() / 1000) + 10000

async function applyBranding(site: string, tenant: string, secret: string, product_name: string, primary: string) {
  version += 1
  const body = JSON.stringify({
    tenant_id: tenant, timestamp: Math.floor(Date.now() / 1000), config_version: version,
    branding: { product_name, primary },
  })
  const signature = createHmac('sha256', secret).update(body).digest('hex')
  const res = await fetch(`${API}/api/method/ho_tenant.api.apply_config`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-HO-Signature': signature, 'X-Frappe-Site-Name': site },
    body,
  })
  expect(res.ok, `apply_config ${site}: ${await res.text()}`).toBeTruthy()
}

async function config(site: string) {
  const res = await fetch(`${API}/api/method/ho_tenant.api.public_config`, {
    headers: { 'X-Frappe-Site-Name': site },
  })
  expect(res.ok).toBeTruthy()
  return (await res.json()).message as Record<string, any>
}

test('two tenant origins share one artifact with separate branding and config', async ({ browser }) => {
  await applyBranding(SITE_A, TENANT_A, SECRET_A, 'Alpha Final', '#112233')
  await applyBranding(SITE_B, TENANT_B, SECRET_B, 'Beta Final', '#445566')
  const cfgA = await config(SITE_A)
  const cfgB = await config(SITE_B)
  expect(cfgA.tenant_name).not.toBe(cfgB.tenant_name)
  expect(cfgA.branding?.product_name).toBe('Alpha Final')
  expect(cfgB.branding?.product_name).toBe('Beta Final')
  expect(JSON.stringify(cfgA)).not.toContain('Beta Final')
  expect(JSON.stringify(cfgB)).not.toContain('Alpha Final')

  for (const [host, site, expected] of [
    [HOST_A, SITE_A, 'Alpha Final'],
    [HOST_B, SITE_B, 'Beta Final'],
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
