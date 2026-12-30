/**
 * Single source of truth for the Home Office apps.
 *
 * Both the router (one lazy route group per app, prefix preserved) and the
 * shell launcher (app switcher) read this list. A per-app port should NOT need
 * to edit this file â€” it only fills in src/apps/<id>/routes.ts. The id here
 * must match the directory name under src/apps/.
 *
 * Logos are the apps' own brand marks, vendored under src/assets/app-logos/ and
 * imported so Vite fingerprints them into the shared shell bundle.
 */
import calendarLogo from '@/assets/app-logos/calendar.svg'
import driveLogo from '@/assets/app-logos/drive.svg'
import mailLogo from '@/assets/app-logos/mail.svg'
import meetLogo from '@/assets/app-logos/meet.svg'
import ravenLogo from '@/assets/app-logos/raven.svg'
import settingsLogo from '@/assets/app-logos/settings.svg'
import teamsLogo from '@/assets/app-logos/teams.svg'
import formsLogo from '@/assets/app-logos/forms.svg'
import { appEnabledByTenant } from '@/boot/tenantConfig'
import { flowEnabled } from '@/apps/flow/availability'
import { appUrl } from '@/utils/runtimeConfig'
import sheetsLogo from '@/assets/app-logos/sheets.svg'
import slidesLogo from '@/assets/app-logos/slides.svg'
import appIcon from '@/assets/brand/app-icon.png'
import logoLockupDark from '@/assets/brand/logo-lockup-dark.png'
import logoLockupLight from '@/assets/brand/logo-lockup-light.png'
import writerLogo from '@/assets/app-logos/writer.svg'
import pdfLogo from '@/assets/app-logos/pdf.svg'
import aiLogo from '@/assets/app-logos/ai.svg'
import signLogo from '@/assets/app-logos/sign.svg'
import flowLogo from '@/assets/app-logos/flow.svg'
import bookingLogo from '@/assets/app-logos/booking.svg'
import { jmapUser, systemUser } from '@/boot/session'
import { appEnabled, isDeskAdmin } from '@/apps/admin/access'

interface SuiteApp {
  id: string
  /** Display name shown in the launcher / top-nav. */
  name: string
  /** URL prefix this app owns. */
  prefix: string
  /** Imported, build-fingerprinted brand-logo URL. */
  logo: string
  /**
   * Has a phone layout, so the suite PWA offers to install from inside it.
   * The install is one app, Home Office; this only says where the offer
   * appears. Set it as each app gets its phone layout.
   */
  pwa?: boolean
  /**
   * Leaves this SPA for another page on the same site. External apps have no
   * route group here (the server renders them), so they are kept out of
   * `SUITE_APPS` and listed in `SUITE_EXTERNAL_APPS` instead.
   */
  href?: string
}

export interface SuiteAppSwitcherItem {
  name: string
  title: string
  route: string
  logo: string
  spa: boolean
}

/** In-app logo: the white Home Office lockup (attached artwork), shared by
 *  every app. Rendered on a navy bar by SuiteLogo so it reads in light/dark. */
export const SUITE_LOGO = logoLockupDark
/** Favicon keeps the colour mark â€” white-on-transparent would vanish in a tab. */
export const SUITE_FAVICON = appIcon
/** Light-mode lockup with the navy wordmark, for light surfaces. */
export const SUITE_LOGO_LIGHT = logoLockupLight
export const SUITE_LOGO_DARK = logoLockupDark

export const SUITE_APPS: SuiteApp[] = [
  { id: 'drive', name: 'Drive', prefix: '/drive', logo: driveLogo },
  { id: 'pdf', name: 'PDF', prefix: '/pdf', logo: pdfLogo },
  { id: 'forms', name: 'Forms', prefix: '/forms', logo: formsLogo, pwa: true },
  { id: 'slides', name: 'Slides', prefix: '/slides', logo: slidesLogo },
  { id: 'writer', name: 'Writer', prefix: '/writer', logo: writerLogo },
  { id: 'sheets', name: 'Sheets', prefix: '/sheets', logo: sheetsLogo },
  { id: 'meet', name: 'Meet', prefix: '/meet', logo: meetLogo },
  { id: 'mail', name: 'Mail', prefix: '/mail', logo: mailLogo, pwa: true },
  { id: 'calendar', name: 'Calendar', prefix: '/calendar', logo: calendarLogo, pwa: true },
  { id: 'admin', name: 'Admin', prefix: '/admin', logo: settingsLogo },
]

/**
 * Apps rendered by the server rather than this SPA. Teams is Frappe Gameplan,
 * mounted at `/g`; it is linked rather than routed so the suite bundle does not
 * carry a second copy of it.
 */
/**
 * New API owns its own OIDC sign-in at /ai/ (the "Continue with Desk SSO"
 * button), so the admin tile opens the dashboard directly. The old
 * /ai/sso/key/generate handshake belonged to LiteLLM and 404s on New API.
 */
const aiHref = '/ai/'

export const SUITE_EXTERNAL_APPS: SuiteApp[] = [
      { id: 'ai', name: 'AI', prefix: '/ai', href: aiHref, logo: aiLogo },
      { id: 'teams', name: 'Teams', prefix: '/g', href: '/g', logo: teamsLogo },
    { id: 'raven', name: 'Chat', prefix: '/raven', href: '/raven', logo: ravenLogo },
  { id: 'sign', name: 'Sign', prefix: '/sign', href: '/sign?auto=1', logo: signLogo },
  // Assistant. Shown only when the tenant's enabled_apps includes "flow"
  // (appAvailable -> appEnabledByTenant) and the app is not closed for the
  // account. Rendered by the server at /flow, like Teams and Chat.
  { id: 'flow', name: 'Assistant', prefix: '/flow', href: '/flow', logo: flowLogo },
  // Booking may be deployed on its own host; that host comes from tenant
  // runtime config. The default is a same-origin path, never a fixed host.
  {
    id: 'tymeslot',
    name: 'Booking',
    prefix: '/tymeslot',
    href: appUrl('booking', appUrl('tymeslot', '/tymeslot/auth/oauth')),
    logo: bookingLogo,
  },
    // Pinned upstream service, served by Traefik under a path on this site.
    // It has an Admin app-access switch like every other app.
]

/** What the '/suite' launcher shows, in order. */
export const SUITE_LAUNCHER_APPS: SuiteApp[] = [
  SUITE_APPS[0], // Drive
  SUITE_APPS[1], // PDF (the single PDF engine; Converter was removed)
  ...SUITE_EXTERNAL_APPS,
  ...SUITE_APPS.slice(2), // Forms â€¦ Admin
]

/**
 * Whether this account may open an app at all: an admin may have closed it, and
 * Admin is offered only to a Desk Admin.
 */
function appAccessible(appId: string): boolean {
  // The AI gateway dashboard is an admin tool, like Admin itself: it is never
  // advertised to other accounts even though the URL is on the same site.
  const adminOnly = appId === 'admin' || appId === 'ai'
  return (
    appEnabled(appId) &&
    // The tenant's plan/entitlements (public_config) hide apps it does not buy.
    appEnabledByTenant(appId) &&
    // Assistant also needs Flow's own answer (it applies its role check).
    (appId !== 'flow' || flowEnabled.value) &&
    (!adminOnly || isDeskAdmin.value)
  )
}

/**
 * Whether this account may see an app in a list: it has to be open, and mail
 * and calendar also need a mailbox. Apps an account cannot use are hidden
 * everywhere, not shown as dead tiles.
 */
export function appAvailable(appId: string): boolean {
  return (
    appAccessible(appId) &&
    (jmapUser.value || (appId !== 'mail' && appId !== 'calendar'))
  )
}

/** The launcher list for the signed-in account: only the apps it can use. */
export function getLauncherApps(): SuiteApp[] {
  return SUITE_LAUNCHER_APPS.filter((app) => appAvailable(app.id))
}

/** Whether the suite PWA's manifest and install offer belong on this app's routes. */
export function isInstallableApp(appId: unknown): boolean {
  return !!SUITE_APPS.find((app) => app.id === appId)?.pwa
}

const SUITE_APP_SWITCHER_ITEMS: SuiteAppSwitcherItem[] = SUITE_LAUNCHER_APPS.map((app) => ({
  name: app.id,
  title: app.name,
  route: app.href || app.prefix,
  logo: app.logo,
  spa: !app.href,
}))

const DESK_APP_SWITCHER_ITEM: SuiteAppSwitcherItem = {
  name: 'frappe',
  title: 'Desk',
  route: '/app',
  logo: '/assets/frappe/images/framework.png',
  spa: false,
}

/**
 * The phone's switcher: the app you are in first, then the other apps with a phone
 * layout (`pwa`) that the desktop menu would offer you. Desk has none, so it is left out.
 */
export function getPhoneAppSwitcherItems(currentApp: string): SuiteAppSwitcherItem[] {
  // The current app stays even for an account without a mailbox: you are in it,
  // so it works. A closed app is still dropped.
  const current = appAccessible(currentApp)
    ? SUITE_APP_SWITCHER_ITEMS.find((app) => app.name === currentApp)
    : undefined
  const others = getAppSwitcherItems(currentApp).filter((app) => isInstallableApp(app.name))
  return [...(current ? [current] : []), ...others]
}

export function getAppSwitcherItems(
  currentApp: string,
  includeCurrent = false,
): SuiteAppSwitcherItem[] {
  const items = [
    ...(systemUser.value ? [DESK_APP_SWITCHER_ITEM] : []),
    ...SUITE_APP_SWITCHER_ITEMS.filter(
      (app) => (includeCurrent || app.name !== currentApp) && appAvailable(app.name),
    ),
  ]
  return items
}
