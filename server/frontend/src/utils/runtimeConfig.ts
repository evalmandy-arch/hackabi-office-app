/**
 * Tenant runtime configuration (T0.2/T0.3 seam).
 *
 * No host is baked into the SPA: `window.__HO_RUNTIME__` is injected by the
 * server at boot (T0.3). Until then, every consumer falls back to a
 * same-origin relative URL and the current host, so one artifact works on any
 * tenant domain and makes no cross-origin requests.
 */

export type SuiteRuntimeConfig = {
  /** Absolute URLs for separately deployed apps, e.g. Booking. */
  appUrls?: Record<string, string>
  /** Additional hosts allowed to open as an in-app native task. */
  nativeAppHosts?: string[]
  /** Domain records of this tenant, used to validate deep links. */
  tenantDomains?: string[]
}

declare global {
  interface Window {
    __HO_RUNTIME__?: SuiteRuntimeConfig
  }
}

export function runtimeConfig(): SuiteRuntimeConfig {
  return typeof window !== 'undefined' ? window.__HO_RUNTIME__ || {} : {}
}

/** Same-origin path by default; an absolute app URL only when tenant config supplies one. */
export function appUrl(id: string, relativeFallback: string): string {
  return runtimeConfig().appUrls?.[id] || relativeFallback
}

/** Hosts that belong to this tenant (the current host is always one of them). */
export function siteHosts(): string[] {
  const hosts = new Set<string>()
  if (typeof window !== 'undefined') hosts.add(window.location.hostname.toLowerCase())
  for (const host of runtimeConfig().tenantDomains || []) hosts.add(host.toLowerCase())
  return [...hosts]
}
