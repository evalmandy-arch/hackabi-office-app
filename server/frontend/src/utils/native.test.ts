import { afterEach, describe, expect, it, vi } from 'vitest'

import { openNativeApp } from './native'

type CapacitorStub = {
  isNativePlatform: () => boolean
  Plugins: Record<string, Record<string, unknown>>
}

function stubCapacitor(openApp: ReturnType<typeof vi.fn>) {
  const cap: CapacitorStub = {
    isNativePlatform: () => true,
    Plugins: { SuiteNative: { openApp } },
  }
  Object.defineProperty(window, 'Capacitor', { value: cap, configurable: true })
}

afterEach(() => {
  Reflect.deleteProperty(window, 'Capacitor')
  Reflect.deleteProperty(window, '__HO_RUNTIME__')
})

function stubTenantRuntime() {
  Object.defineProperty(window, '__HO_RUNTIME__', {
    value: { nativeAppHosts: ['book.hackabi.com'] },
    configurable: true,
  })
}

describe('native app launch', () => {
  it('opens Booking in the installed shell instead of the browser', () => {
    const openApp = vi.fn()
    stubCapacitor(openApp)
    stubTenantRuntime()

    expect(openNativeApp({ route: 'https://book.hackabi.com/', title: 'Booking' })).toBe(true)
    expect(openApp).toHaveBeenCalledWith(
      expect.objectContaining({ route: 'https://book.hackabi.com/', title: 'Booking' }),
    )
  })

  it('still accepts paths on this site', () => {
    const openApp = vi.fn()
    stubCapacitor(openApp)

    expect(openNativeApp({ route: '/sheets', title: 'Sheets' })).toBe(true)
    expect(openApp.mock.calls[0][0].route).toBe('/sheets')
  })

  it('refuses arbitrary hosts and non-https URLs', () => {
    const openApp = vi.fn()
    stubCapacitor(openApp)
    stubTenantRuntime()

    expect(openNativeApp({ route: 'https://evil.example/' })).toBe(false)
    expect(openNativeApp({ route: 'http://book.hackabi.com/' })).toBe(false)
    expect(openApp).not.toHaveBeenCalled()
  })
})
