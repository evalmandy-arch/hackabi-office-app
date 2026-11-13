import { SUITE_APPS, isInstallableApp } from '@/apps/registry'
import { appEnabled } from '@/apps/admin/access'
import { readString, writeString } from '@/utils/localStorage'

// Where the installed suite opens. Its manifest cannot name a moving target, so
// its start URL is a shell route that comes here for the app the phone was last
// in. Only the apps with a phone layout are remembered, so a launch always
// lands in one. A notification is not a launch - it opens the URL it carries
// and never passes through here.
const KEY = 'suite:last-app'

// Mail before there is an app to remember: it is what the mail-only PWA opened
// to, and on iOS this is every fresh install, since a home-screen app has its
// own storage and nothing remembered in Safari carries over. The launcher is
// the fallback once its phone layout is ready.
const FALLBACK_APP = 'mail'

export function rememberLastApp(appId: unknown): void {
	if (isInstallableApp(appId)) writeString(KEY, appId as string)
}

/**
 * The prefix to open the suite at: the last remembered app's, or mail's.
 *
 * A remembered app an admin has since closed is skipped - the phone must land
 * in an app this account can still use, never on one the router only bounces
 * back to the launcher.
 */
export function lastAppPrefix(): string {
	const reachable = SUITE_APPS.filter((app) => app.pwa && appEnabled(app.id))
	const remembered = reachable.find((app) => app.id === readString(KEY))
	const fallback = reachable.find((app) => app.id === FALLBACK_APP) ?? reachable[0]
	return (remembered ?? fallback)?.prefix ?? '/suite'
}
