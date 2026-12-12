import { describe, expect, it, vi } from 'vitest'

import { appEnabledByTenant, enabledApps, loadTenantConfig } from './tenantConfig'
import { appUrl } from '@/utils/runtimeConfig'

function response(payload: unknown, ok = true) {
  return { ok, json: async () => ({ message: payload }) } as unknown as Response
}

describe('tenant app entitlements', () => {
  it('shows every app when the endpoint is unavailable', () => {
    enabledApps.value = null
    expect(appEnabledByTenant('mail')).toBe(true)
  })

  it('hides apps the tenant has not enabled', () => {
    enabledApps.value = ['drive', 'writer']
    expect(appEnabledByTenant('drive')).toBe(true)
    expect(appEnabledByTenant('mail')).toBe(false)
    enabledApps.value = null
  })

  it('treats an empty enabled_apps list as every app enabled', async () => {
    await loadTenantConfig(async () => response({ enabled_apps: [] }))
    expect(appEnabledByTenant('mail')).toBe(true)
  })

  it('keeps same-origin defaults when app_urls is empty', async () => {
    await loadTenantConfig(async () => response({ app_urls: {} }))
    expect(appUrl('booking', appUrl('tymeslot', '/tymeslot/auth/oauth'))).toBe('/tymeslot/auth/oauth')
  })

  it('uses the tenant app URL when public_config supplies one', async () => {
    await loadTenantConfig(async () =>
      response({ app_urls: { booking: 'https://booking.localtest.me/auth/oauth' } }),
    )
    expect(appUrl('booking', appUrl('tymeslot', '/tymeslot/auth/oauth'))).toBe(
      'https://booking.localtest.me/auth/oauth',
    )
  })

  it('gives up after the timeout and keeps defaults', async () => {
    const fetcher = vi.fn(
      (_url: RequestInfo | URL, init?: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () => reject(new Error('aborted')))
        }),
    )
    const started = Date.now()
    const config = await loadTenantConfig(fetcher as unknown as typeof fetch, 50)
    expect(config).toEqual({})
    expect(Date.now() - started).toBeLessThan(1_000)
    expect(appEnabledByTenant('mail')).toBe(true)
  })
})
