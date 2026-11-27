import { afterEach, describe, expect, it } from 'vitest'

import { jmapUser, systemUser } from '@/boot/session'
import { disabledApps, isDeskAdmin } from '@/apps/admin/access'
import {
	SUITE_EXTERNAL_APPS,
	getAppSwitcherItems,
	getLauncherApps,
	getPhoneAppSwitcherItems,
} from './registry'

const names = (currentApp: string) => getPhoneAppSwitcherItems(currentApp).map((app) => app.name)
const launcherNames = () => getLauncherApps().map((app) => app.id)
const switcherNames = (currentApp: string, includeCurrent = false) =>
	getAppSwitcherItems(currentApp, includeCurrent).map((app) => app.name)

describe('getPhoneAppSwitcherItems', () => {
	afterEach(() => {
		jmapUser.value = false
		systemUser.value = false
		isDeskAdmin.value = false
		disabledApps.value = []
	})

	it('leads with the current app, then only the other apps with a phone layout', () => {
		jmapUser.value = true
		expect(names('mail')).toEqual(['mail', 'forms', 'calendar'])
		expect(names('calendar')).toEqual(['calendar', 'forms', 'mail'])
	})

	it('leaves Desk out even for a system user, since it has no phone layout', () => {
		jmapUser.value = true
		systemUser.value = true
		expect(names('mail')).toEqual(['mail', 'forms', 'calendar'])
	})

	it('offers no other app the desktop menu would not', () => {
		jmapUser.value = false
		expect(names('mail')).toEqual(['mail', 'forms'])
	})

	it('can include the current app for the command palette', () => {
		jmapUser.value = true
		expect(getAppSwitcherItems('mail', true).map((app) => app.name)).toContain('mail')
	})
})

describe('the AI tile', () => {
	it('starts Suite SSO and returns to the gateway dashboard, not its login page', () => {
		const ai = SUITE_EXTERNAL_APPS.find((app) => app.id === 'ai')
		expect(ai?.href).toBeTruthy()
		const url = new URL(ai!.href!, window.location.origin)
		expect(url.pathname).toBe('/ai/sso/key/generate')
		expect(url.searchParams.get('return_to')).toBe(`${window.location.origin}/ai/ui/`)
	})
})

describe('app access', () => {
	afterEach(() => {
		jmapUser.value = false
		systemUser.value = false
		isDeskAdmin.value = false
		disabledApps.value = []
	})

	it('hides an app an admin has closed from every list', () => {
		jmapUser.value = true
		disabledApps.value = ['meet', 'calendar']

		expect(launcherNames()).not.toContain('meet')
		expect(launcherNames()).not.toContain('calendar')

		expect(switcherNames('mail')).not.toContain('meet')
		expect(switcherNames('mail')).not.toContain('calendar')

		expect(names('mail')).not.toContain('calendar')
		// Even the "current app" row the command palette adds is not offered.
		expect(switcherNames('calendar', true)).not.toContain('calendar')
		expect(names('calendar')).not.toContain('calendar')
	})

	it('leaves every other app visible', () => {
		jmapUser.value = true
		disabledApps.value = ['meet']

		expect(launcherNames()).toContain('mail')
		expect(launcherNames()).toContain('drive')
		expect(switcherNames('mail')).toContain('drive')
	})

	it('shows Admin to a desk admin and hides it from everyone else', () => {
		expect(launcherNames()).not.toContain('admin')
		expect(switcherNames('mail')).not.toContain('admin')

		isDeskAdmin.value = true
		expect(launcherNames()).toContain('admin')
		expect(switcherNames('mail')).toContain('admin')
	})

	it('honours a closed app for a desk admin too', () => {
		isDeskAdmin.value = true
		disabledApps.value = ['admin']
		expect(launcherNames()).not.toContain('admin')
		expect(switcherNames('mail')).not.toContain('admin')
	})
})
