/**
 * The native shell's side of the web layer.
 *
 * The app is the same Suite SPA the browser loads; this module only wires the
 * handful of capabilities that exist solely inside the Android/iOS shell:
 *
 *   - deep links and tenant universal links  -> vue-router navigation
 *   - the hardware back button               -> router.back() or "to tray"
 *   - files that arrived via "Open with" /
 *     the Share sheet                        -> Drive upload, then open it
 *
 * Everything is guarded. In a normal browser `window.Capacitor` is absent (or
 * `isNativePlatform()` is false), so every function here is a no-op and the
 * web build behaves exactly as before. Nothing is bundled from Capacitor:
 * the native runtime injects its bridge into this page, and we talk to it
 * through the public `window.Capacitor` shape.
 *
 * Native contract (mobile/android/…/SuiteNativePlugin.java):
 *   pendingShare()        -> { items: [{ name, uri }] }
 *   uploadPending({csrf}) -> { uploaded, failed, files: [{ name, fileName }] }
 *   event "shareReceived" -> { items: [...] }   (share while app is running)
 */
import { toast } from 'frappe-ui'
import type { Router } from 'vue-router'

import { getSessionUser } from '@/boot/session'
import { parseDeepLink } from '@/utils/deepLink'
import { runtimeConfig } from '@/utils/runtimeConfig'

type SharedItem = { name?: string; uri?: string }
type UploadedFile = { name?: string; fileName?: string }
type UploadResult = { uploaded?: number; failed?: number; files?: UploadedFile[]; error?: string }
type OpenAppOptions = { route: string; name?: string; title?: string }
type ListenerHandle = { remove: () => void | Promise<void> }

type NativePlugin = {
  addListener?: (
    event: string,
    handler: (data: unknown) => void,
  ) => Promise<ListenerHandle> | ListenerHandle
  minimizeApp?: () => Promise<void> | void
  getLaunchUrl?: () => Promise<{ url?: string } | null | undefined>
  getInfo?: () => Promise<{ name?: string; id?: string; version?: string; build?: string } | null | undefined>
  pendingShare?: () => Promise<{ items?: SharedItem[] } | null | undefined>
  uploadPending?: (options: { csrfToken: string }) => Promise<UploadResult>
  openApp?: (options: OpenAppOptions) => Promise<void> | void
  // Meet's Android-only capabilities (mobile/android/…/MeetNativePlugin.java).
  screenShareSupported?: () => Promise<{ supported?: boolean } | null | undefined>
  startScreenShare?: () => Promise<{ started?: boolean } | null | undefined>
  stopScreenShare?: () => Promise<{ stopped?: boolean } | null | undefined>
  pictureInPictureSupported?: () => Promise<{ supported?: boolean } | null | undefined>
  enterPictureInPicture?: (options?: {
    width?: number
    height?: number
  }) => Promise<{ entered?: boolean } | null | undefined>
  enableAutoPictureInPicture?: () => Promise<{ enabled?: boolean } | null | undefined>
}

type CapacitorGlobal = {
  isNativePlatform?: () => boolean
  Plugins?: Record<string, NativePlugin>
}

function capacitor(): CapacitorGlobal | null {
  const cap = (window as unknown as { Capacitor?: CapacitorGlobal }).Capacitor
  if (!cap || typeof cap.isNativePlatform !== 'function' || !cap.isNativePlatform()) return null
  return cap
}

/** True only inside the installed app, never in a browser tab. */
export function isNativeApp(): boolean {
  return capacitor() !== null
}

/**
 * The installed shell's own version, for surfaces that answer "am I running
 * the current build?" — the About panel and the launcher's footer. Returns
 * null outside the shell or when the App plugin is absent.
 */
export async function getShellVersion(): Promise<string | null> {
  const app = plugin('App')
  if (typeof app?.getInfo !== 'function') return null
  try {
    const info = await app.getInfo()
    if (!info?.version) return null
    return info.version === info.build ? info.version : `${info.version} (build ${info.build ?? '?'})`
  } catch {
    return null
  }
}

/**
 * Launch another app inside the installed shell: a separate Android task
 * pinned to `route`, labelled `title`, with the usual minimize/switch/recents
 * treatment and one shared login session. Returns false in a browser so the
 * caller can fall back to `window.open`.
 *
 * The destination is validated here and again on the native side: either a
 * path on this site, or one of the Suite's own hosts (Booking). No arbitrary
 * external URL can start a task.
 */
/** Tenant-supplied hosts that may open as their own in-app task (T0.3 runtime config). */
function nativeAppHosts(): string[] {
  return (runtimeConfig().nativeAppHosts || []).map((host) => host.toLowerCase())
}

/** Validate and normalise the destination passed to the native task launcher. */
function nativeTarget(route: string): string | null {
  try {
    // Relative paths are resolved natively against the packaged site origin.
    if (route.startsWith('/') && !route.includes('://')) return route
    const url = new URL(route)
    if (url.protocol !== 'https:') return null
    const host = url.hostname.toLowerCase()
    if (host !== window.location.hostname.toLowerCase() && !nativeAppHosts().includes(host)) return null
    return url.toString()
  } catch {
    return null
  }
}

export function openNativeApp(options: OpenAppOptions): boolean {
  const target = nativeTarget(options.route)
  if (!target) return false
  const suite = plugin('SuiteNative')
  if (typeof suite?.openApp !== 'function') return false
  try {
    void suite.openApp({ ...options, route: target })
    return true
  } catch {
    return false
  }
}

function plugin(name: string): NativePlugin | null {
  return capacitor()?.Plugins?.[name] ?? null
}

/** Meet's native plugin exists only in the installed Android shell. */
export function hasNativeMeet(): boolean {
  const meet = plugin('MeetNative')
  return !!meet && typeof meet.startScreenShare === 'function'
}

export async function nativeMeetScreenShareSupported(): Promise<boolean> {
  const meet = plugin('MeetNative')
  if (typeof meet?.screenShareSupported !== 'function') return false
  try {
    return !!(await meet.screenShareSupported())?.supported
  } catch {
    return false
  }
}

export async function nativeMeetStartScreenShare(): Promise<boolean> {
  const meet = plugin('MeetNative')
  if (typeof meet?.startScreenShare !== 'function') return false
  try {
    return !!(await meet.startScreenShare())?.started
  } catch (error) {
    console.warn('Native screen capture was refused:', error)
    return false
  }
}

export async function nativeMeetStopScreenShare(): Promise<void> {
  const meet = plugin('MeetNative')
  if (typeof meet?.stopScreenShare !== 'function') return
  try {
    await meet.stopScreenShare()
  } catch {
    /* stopping is best-effort; the canvas stream still ends locally */
  }
}

/** Ask the shell to float the call automatically when the app is backgrounded. */
export async function nativeEnableAutoPictureInPicture(): Promise<boolean> {
  const meet = plugin('MeetNative')
  if (typeof meet?.enableAutoPictureInPicture !== 'function') return false
  try {
    return !!(await meet.enableAutoPictureInPicture())?.enabled
  } catch (error) {
    console.warn('Automatic picture-in-picture was refused:', error)
    return false
  }
}

export interface NativeMeetResult {
  entered: boolean
  reason?: string
}

/** Detailed variant so the UI can show why Android refused the floating window. */
export async function nativeMeetEnterPictureInPictureDetailed(
  width = 16,
  height = 9,
): Promise<NativeMeetResult> {
  const meet = plugin('MeetNative')
  if (typeof meet?.enterPictureInPicture !== 'function') {
    return { entered: false, reason: 'This app build has no floating-window support' }
  }
  try {
    const result = await meet.enterPictureInPicture({ width, height })
    if (!result?.entered) {
      return { entered: false, reason: 'Android refused to open the floating window' }
    }
    return { entered: true }
  } catch (error) {
    const reason = error instanceof Error ? error.message : String(error)
    console.warn('Picture-in-picture was refused:', reason)
    return { entered: false, reason }
  }
}

export async function nativeMeetEnterPictureInPicture(
  width = 16,
  height = 9,
): Promise<boolean> {
  return (await nativeMeetEnterPictureInPictureDetailed(width, height)).entered
}

/** JPEG frames from Android MediaProjection, delivered as raw base64. */
export function onNativeScreenFrame(handler: (base64: string) => void): void {
  listen(plugin('MeetNative'), 'screenFrame', (data) => {
    const frame = (data as { data?: string } | null)?.data
    if (frame) handler(frame)
  })
}

/** Capture failed or was stopped by the system, with a reason for the UI. */
export function onNativeScreenShareError(handler: (message: string) => void): () => void {
  return listen(plugin('MeetNative'), 'screenShareError', (data) => {
    const message = (data as { message?: string } | null)?.message
    if (message) handler(message)
  })
}

/** Stage markers from Android so a silent capture failure is diagnosable. */
export function onNativeScreenShareStatus(handler: (stage: string) => void): () => void {
  return listen(plugin('MeetNative'), 'screenShareStatus', (data) => {
    const stage = (data as { stage?: string } | null)?.stage
    if (stage) handler(stage)
  })
}

/**
 * Register a native listener, tolerating a bridge that has none. Returns a
 * detach function so a repeated screen share does not stack listeners.
 */
function listen(
  target: NativePlugin | null,
  event: string,
  handler: (data: unknown) => void,
): () => void {
  let handle: Promise<ListenerHandle> | ListenerHandle | undefined
  try {
    handle = target?.addListener?.(event, handler)
    if (handle && typeof (handle as Promise<ListenerHandle>).catch === 'function') {
      void (handle as Promise<ListenerHandle>).catch(() => {})
    }
  } catch {
    /* older bridge: the listener is simply absent */
    return () => {}
  }
  return () => {
    try {
      if (handle && typeof (handle as ListenerHandle).remove === 'function') {
        void (handle as ListenerHandle).remove()
      } else if (handle && typeof (handle as Promise<ListenerHandle>).then === 'function') {
        void (handle as Promise<ListenerHandle>)
          .then((resolved) => resolved?.remove?.())
          .catch(() => {})
      }
    } catch {
      /* the page is going away; the bridge cleans up with it */
    }
  }
}

/** Navigate to a parsed deep link, without breaking an in-page editor. */
function followDeepLink(router: Router, url: string | null | undefined) {
  const link = parseDeepLink(url)
  if (!link) return
  if (router.currentRoute.value.fullPath === link.path) return
  void router.push(link.path).catch(() => {})
}

/**
 * Upload whatever arrived from "Open with"/Share, then open it.
 * The intent is only consumed once an upload can actually run, so a
 * signed-out launch goes to the login page with the file still pending.
 */
async function uploadShared(suite: NativePlugin, router: Router) {
  if (!getSessionUser()) {
    window.location.href = `/login?redirect-to=${encodeURIComponent('/drive')}`
    return
  }
  if (typeof suite.uploadPending !== 'function') return

  let result: UploadResult
  try {
    result = await suite.uploadPending({ csrfToken: window.csrf_token ?? '' })
  } catch {
    toast.error('Could not add that file to Drive.')
    return
  }

  const files = result?.files ?? []
  if (result?.failed || !files.length) {
    toast.error(result?.error ? `Upload failed: ${result.error}` : 'Could not add that file to Drive.')
    return
  }

  toast.success(files.length === 1 ? 'Added to Drive.' : `Added ${files.length} files to Drive.`)

  // One file: open it, which is what "Open with" promised. Several: show them.
  const only = files.length === 1 ? files[0]?.name : null
  void router
    .push(only ? `/drive/f/${encodeURIComponent(only)}` : '/drive/recents')
    .catch(() => {})
}

async function takePendingShare(suite: NativePlugin, router: Router) {
  if (typeof suite.pendingShare !== 'function') return
  try {
    const pending = await suite.pendingShare()
    if (!pending?.items?.length) return
  } catch {
    return
  }
  await uploadShared(suite, router)
}

/**
 * Install the native listeners. Call once, after the router is ready.
 * Resolves immediately in a browser.
 */
export async function initNativeApp(router: Router): Promise<void> {
  if (!isNativeApp()) return

  const app = plugin('App')
  const suite = plugin('SuiteNative')

  // Deep links arrive while the app is running.
  listen(app, 'appUrlOpen', (data) => {
    followDeepLink(router, (data as { url?: string } | null)?.url)
  })

  // Android hardware/task back: step back through the SPA, and at the root go
  // to the tray instead of closing the app (the promise the old shell made; a
  // user never loses their place by tapping Back once too often).
  //
  // History entries may carry no `back` link (fresh deep link into `xlsx/<id>`
  // or `docx/<id>`) — historically `history.state` was outright null on those,
  // which threw through this handler and dropped the tap. Always fall through
  // to minimise in that case.
  listen(app, 'backButton', (event) => {
    void event
    const state = (router.options.history as unknown as { state?: { back?: unknown } | null } | undefined)?.state
    if (state && typeof state.back === 'string' && state.back.length > 0) {
      router.back()
      return
    }
    try {
      void Promise.resolve(app?.minimizeApp?.()).catch(() => {})
    } catch {
      /* nothing else we can do */
    }
  })

  // Cold start from a link (the listener above only sees later intents).
  try {
    const launch = await app?.getLaunchUrl?.()
    followDeepLink(router, launch?.url)
  } catch {
    /* no launch URL */
  }

  // A share that arrives while the app is already open.
  listen(suite, 'shareReceived', () => {
    if (suite) void uploadShared(suite, router)
  })

  // A file opened from another app before the SPA booted.
  if (suite) await takePendingShare(suite, router)

  // Push notifications are scaffolded but not wired: that needs a Firebase
  // project (google-services.json) plus a Frappe endpoint mapping FCM tokens to
  // users. Documented in mobile/README.md — do not fake a token here.
}
