import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { disabledApps } from '@/apps/admin/access'
import { lastAppPrefix, rememberLastApp } from './lastApp'

describe('lastApp', () => {
	beforeEach(() => localStorage.clear())
	afterEach(() => {
		disabledApps.value = []
	})

	it('opens mail before any app is remembered', () => {
		expect(lastAppPrefix()).toBe('/mail')
	})

	it('opens the app the phone was last in', () => {
		rememberLastApp('calendar')
		expect(lastAppPrefix()).toBe('/calendar')
		rememberLastApp('mail')
		expect(lastAppPrefix()).toBe('/mail')
	})

	it('remembers only the apps that make the install offer', () => {
		rememberLastApp('calendar')
		rememberLastApp('drive')
		rememberLastApp(undefined)
		expect(lastAppPrefix()).toBe('/calendar')
	})

	it('skips a remembered app that has since been closed', () => {
		rememberLastApp('calendar')
		disabledApps.value = ['calendar']
		expect(lastAppPrefix()).toBe('/mail')
	})

	it('falls back to another app with a phone layout when mail is closed', () => {
		disabledApps.value = ['mail']
		expect(lastAppPrefix()).toBe('/forms')
	})
})
