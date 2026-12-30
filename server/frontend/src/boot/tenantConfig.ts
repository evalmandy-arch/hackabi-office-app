/**
 * Tenant runtime configuration loaded from `ho_tenant.api.public_config`
 * before the SPA mounts (T0.3).
 *
 * Only public values are consumed here: branding, enabled apps, app URLs and
 * the tenant's domains. A missing or failed endpoint keeps the safe defaults,
 * so the same artifact still works on any tenant domain (T0.2 rule).
 */
import { reactive, ref } from 'vue'

export type PublicTenantConfig = {
  tenant_name?: string
  primary_domain?: string
  enabled_apps?: string[]
  branding?: Record<string, string>
  app_urls?: Record<string, string>
  native_app_hosts?: string[]
  tenant_domains?: string[]
  config_version?: number
}

export const tenantBranding = reactive<Record<string, string>>({})
/** null = endpoint unavailable: show every app the account may use. */
export const enabledApps = ref<string[] | null>(null)

/** Only launcher names ever reach the UI. */
export function appEnabledByTenant(appId: string): boolean {
  return enabledApps.value === null || enabledApps.value.includes(appId)
}

function applyBranding(branding: Record<string, string>) {
  Object.assign(tenantBranding, branding)
  const root = document.documentElement
  for (const [key, value] of Object.entries(branding)) {
    if (!value) continue
    if (key === 'product_name') document.title = value
    else if (/^[a-z0-9-]+$/.test(key) && (value.startsWith('#') || /^\d/.test(value))) {
      root.style.setProperty(`--ho-brand-${key}`, value)
    }
  }
}

/** Never hold the first paint for more than this long. */
export const CONFIG_TIMEOUT_MS = 2_000

export async function loadTenantConfig(
  fetcher: typeof fetch = fetch,
  timeoutMs = CONFIG_TIMEOUT_MS,
): Promise<PublicTenantConfig> {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const response = await fetcher('/api/method/ho_tenant.api.public_config', {
      credentials: 'same-origin',
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    })
    if (!response.ok) return {}
    const config: PublicTenantConfig = (await response.json())?.message ?? {}
    // An empty list means "every app": a tenant with no entitlement list yet
    // must not be locked out, and an empty app_urls map keeps same-origin.
    enabledApps.value = Array.isArray(config.enabled_apps) && config.enabled_apps.length
      ? config.enabled_apps
      : null
    applyBranding(config.branding || {})
    window.__HO_RUNTIME__ = {
      ...(window.__HO_RUNTIME__ || {}),
      appUrls: { ...(window.__HO_RUNTIME__?.appUrls || {}), ...(config.app_urls || {}) },
      nativeAppHosts: config.native_app_hosts || window.__HO_RUNTIME__?.nativeAppHosts || [],
      tenantDomains: config.tenant_domains || window.__HO_RUNTIME__?.tenantDomains || [],
    }
    return config
  } catch {
    // Timeout, offline or endpoint missing: keep the safe defaults.
    return {}
  } finally {
    clearTimeout(timer)
  }
}
