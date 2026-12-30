/**
 * Per-account app access, shared by the launcher, the app switcher and the
 * router guard.
 *
 * The shell is served with the values already in the page (`window.suite_*`,
 * from www/suite.py), so a disabled app is never mounted on first paint. They
 * are refreshed while the session runs, at most once every half minute: an
 * admin closing an app reaches the other person on their next screen change
 * without costing a round trip on every click.
 */
import { ref } from 'vue'
import { createResource } from 'frappe-ui'

// Same test the session store uses: Jinja served the boot globals, so the
// values are already in the page. In the Vite dev server they are not, and the
// resource below fills them in.
const hasServerBoot =
  typeof window !== 'undefined' && typeof window.suite_is_onboarded !== 'undefined'

export const isDeskAdmin = ref(hasServerBoot ? !!window.suite_is_desk_admin : false)

export const disabledApps = ref<string[]>(
  hasServerBoot && Array.isArray(window.suite_disabled_apps)
    ? window.suite_disabled_apps.map(String)
    : [],
)

const accessResource = createResource({
  url: 'suite.suite_core.api.admin.get_my_access',
})

const FRESH_FOR_MS = 30_000

let pending: Promise<void> | undefined
let refreshedAt = 0

/** Refresh the access flags; a no-op while the last answer is still fresh. */
export function ensureAccess(force = false): Promise<void> {
  if (!force && refreshedAt && Date.now() - refreshedAt < FRESH_FOR_MS) {
    return Promise.resolve()
  }
  pending ??= accessResource
    .fetch()
    .then((data) => {
      if (!data) return
      isDeskAdmin.value = !!data.is_desk_admin
      disabledApps.value = Array.isArray(data.disabled_apps)
        ? data.disabled_apps.map(String)
        : []
      refreshedAt = Date.now()
    })
    .catch(() => {
      // Keep whatever the shell told us; a failed refresh must not lock the
      // desk, and the next navigation tries again.
    })
    .finally(() => {
      pending = undefined
    })
  return pending
}

/** Whether this account may open an app. Unknown ids are left to the registry. */
export function appEnabled(appId: string): boolean {
  return !disabledApps.value.includes(appId)
}
