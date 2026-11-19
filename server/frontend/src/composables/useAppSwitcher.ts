import { computed, h } from 'vue'
import { useRouter, type Router } from 'vue-router'

import { getAppSwitcherItems } from '@/apps/registry'
import { translate as __ } from '@/boot/translation'
import { openNativeApp } from '@/utils/native'

import type { SuiteAppSwitcherItem } from '@/apps/registry'

/**
 * Leave for another app. The apps share this SPA on the web, but every launch
 * is its own destination anyway: a new browser tab, or a separate task inside
 * the installed Android shell (AppTaskActivity) that you minimise, switch to
 * and use side by side with the rest, one login session. Desk is a separate
 * page; it opens in that destination as well.
 */
export const openApp = (router: Router, app: SuiteAppSwitcherItem) => {
  void router
  if (openNativeApp({ route: app.route, name: app.name, title: app.title })) return
  window.open(app.route, '_blank', 'noopener,noreferrer')
}

export function useAppSwitcher(
	currentAppId: string,
	beforeNavigate?: () => boolean | void | Promise<boolean | void>,
) {
	const router = useRouter()

	return computed(() => ({
		label: __('Apps'),
		icon: 'lucide-layout-grid',
		submenu: getAppSwitcherItems(currentAppId).map((app) => ({
			label: app.title,
			icon: h('img', { src: app.logo, class: '!size-6' }),
			onClick: async () => {
				if ((await beforeNavigate?.()) === false) return
				openApp(router, app)
			},
		})),
	}))
}
