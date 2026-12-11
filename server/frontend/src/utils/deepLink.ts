/**
 * Deep-link parsing for the native shell (hackabi://…).
 *
 * Kept free of every dependency so it can be unit-tested without a browser or
 * Capacitor. The shell (mobile/android …/SuiteNativePlugin.java) and the
 * manifest's intent filters know the same vocabulary:
 *
 *   hackabi://file/<entity>      a Drive file (the file page picks the editor)
 *   hackabi://doc/<entity>       same, named for the Writer intent
 *   hackabi://sheet/<entity>     same, named for the Sheets intent
 *   hackabi://present/<entity>   same, named for the Slides intent
 *   hackabi://drive/f/<entity>   a full site path after the scheme
 *   hackabi:///writer/docx/<id>  a full site path with no authority
 *
 * Universal links on the tenant host are accepted too, because Android may
 * verify them later without any manifest change on our side.
 *
 * Everything maps to a SITE PATH inside the one Suite SPA. Nothing here opens
 * a second app shell, and nothing maps to an external origin: unknown hosts,
 * schemes and paths return null and are ignored.
 */

import { runtimeConfig } from '@/utils/runtimeConfig'

export type DeepLink = { path: string }

/** Hosts that name a file/folder rather than a site path. */
const FILE_ALIASES: Record<string, string> = {
  file: 'file',
  doc: 'file',
  word: 'file',
  document: 'file',
  sheet: 'file',
  cell: 'file',
  present: 'file',
  slide: 'file',
}

/** App prefixes the SPA serves; anything else is not ours. */
const APP_PREFIXES = [
  'drive',
  'writer',
  'sheets',
  'slides',
  'suite',
  'mail',
  'calendar',
  'forms',
  'meet',
  'pdf',
  'admin',
]

/** Hosts served by this tenant: the current host plus registry domain records.
 *  Computed per call because runtime config is injected after module load. */
function tenantHosts(): string[] {
  const hosts = new Set<string>()
  if (typeof window !== 'undefined') hosts.add(window.location.hostname.toLowerCase())
  for (const host of runtimeConfig().tenantDomains || []) hosts.add(host.toLowerCase())
  return [...hosts]
}

function isSitePath(path: string): boolean {
  if (!path.startsWith('/') || path.startsWith('//')) return false
  const first = path.slice(1).split(/[/?#]/)[0]
  // Public forms live at /f/<slug>; every app lives under its own prefix.
  return first === 'f' || APP_PREFIXES.includes(first)
}

function normalise(path: string, search: string): DeepLink | null {
  const target = path + (search || '')
  return isSitePath(target) ? { path: target } : null
}

/**
 * Turn a launch/share/intent URL into a Suite route path.
 * @returns null when the link is not ours (the caller ignores it).
 */
export function parseDeepLink(raw?: string | null): DeepLink | null {
  if (!raw) return null

  let url: URL
  try {
    url = new URL(raw)
  } catch {
    return null
  }

  const scheme = url.protocol.replace(/:$/, '').toLowerCase()

  if (scheme === 'hackabi') {
    const host = url.hostname.toLowerCase()

    // hackabi:///drive/f/<id> - no authority, the path is the site path.
    if (!host) return normalise(url.pathname, url.search)

    // The authority is an app prefix (hackabi://slides/presentation/p1).
    if (APP_PREFIXES.includes(host)) {
      return normalise(`/${host}${url.pathname}`, url.search)
    }

    if (host in FILE_ALIASES) {
      const id = decodeURIComponent(url.pathname.replace(/^\/+/, '').split('/')[0] || '')
      if (!id) return { path: '/drive' }
      return { path: `/drive/f/${encodeURIComponent(id)}` }
    }

    return null
  }

  if ((scheme === 'https' || scheme === 'http') && tenantHosts().includes(url.hostname.toLowerCase())) {
    return normalise(url.pathname, url.search)
  }

  return null
}
