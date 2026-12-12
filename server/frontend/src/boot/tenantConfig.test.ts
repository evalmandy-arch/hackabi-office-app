import { describe, expect, it } from 'vitest'

import { appEnabledByTenant, enabledApps } from './tenantConfig'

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
})
