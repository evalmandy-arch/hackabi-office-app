/**
 * Assistant (Flow) availability.
 *
 * The launcher tile is shown only when:
 * - the tenant's enabled_apps includes "flow" (checked in the registry), and
 * - Flow itself says it is enabled for this user (`is_enabled`).
 *
 * The role check is Flow's own: `is_enabled` is answered by the server after
 * Frappe's Flow role/permission hooks run, so the client never duplicates role
 * names. Only `is_enabled` is called here - the setup/connect methods
 * (`setup_options`, `connect`, `use_site_key`, ...) are never reachable from
 * the drawer.
 */
import { createResource } from 'frappe-ui'
import { ref } from 'vue'

export const flowEnabled = ref(false)

const flowStatus = createResource({
  url: 'frappe.flow.api.api.is_enabled',
  method: 'GET',
  // v2: guests used to receive a 403 on is_enabled; clearing the old cached
  // false result lets a returning browser show Assistant after the fix.
  cache: 'flow-is-enabled-v2',
  onSuccess(data: unknown) {
    flowEnabled.value = Boolean(data)
  },
  onError() {
    flowEnabled.value = false
  },
})

/** Ask once at boot; a failure leaves the tile hidden rather than broken. */
export function refreshFlowAvailability(): void {
  if (!flowStatus.fetched) void flowStatus.fetch()
}
