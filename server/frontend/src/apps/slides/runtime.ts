import type { RouteLocationNormalized, RouteLocationNormalizedLoaded } from 'vue-router'

import { getSessionUser } from '@/boot/session'
import { claimSlidesCachesFor } from '@/apps/slides/utils/serviceWorker'

/**
 * OpenPresent is the only Slides editor. The runtime keeps the suite-wide
 * service-worker user claim; Drive permissions are enforced by the API that
 * hands the file bytes to the engine, not by a route-local editor guard.
 */
export const beforeEach = async (
  _to: RouteLocationNormalized,
  _from: RouteLocationNormalizedLoaded,
) => {
  const user = getSessionUser()
  if (user) await claimSlidesCachesFor(user).catch(() => {})
}
