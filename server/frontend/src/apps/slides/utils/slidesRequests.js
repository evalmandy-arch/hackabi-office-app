// the url contract between the page and the worker: which requests are slides'
// and what the worker may store for them. shared by the service worker, so
// nothing here may import app modules
import { PIN_HEADER } from './slidesCaches'

// marks an owner's /private/files/ request as slides media
export const SLIDES_MEDIA_PARAM = 'slides_media'
export const MEDIA_PROXY_PATH = '/api/method/suite.slides.api.file.get_media_file'

// set by suite/www/suite.py on the shell it renders to a logged-out visitor
const GUEST_HEADER = 'x-suite-guest'

const isMedia = (url) =>
	url.pathname.startsWith(MEDIA_PROXY_PATH) ||
	(url.pathname.startsWith('/private/files/') && url.searchParams.has(SLIDES_MEDIA_PARAM))
const isAPI = (url) => url.pathname.startsWith('/api/method/suite.slides.')
// the owner's editor loads the document itself through the generic client
const isPresentationDoc = (url) =>
	url.pathname === '/api/method/frappe.client.get' &&
	url.searchParams.get('doctype') === 'Presentation'

// every file under the bundle path is content-hashed, so a hit can never be stale
export const isBundleAsset = (url) =>
	url.pathname.startsWith('/assets/suite/frontend/assets/') && !url.pathname.endsWith('.map')
// fonts, served under stable names
const isSlidesStatic = (url) => url.pathname.startsWith('/assets/suite/slides/')

// Writer/Sheets/Slides engines and the pdfcraft workbench are build-addressed
// static trees. Cache them like bundle assets: a build id cannot go stale.
export const isEngineAsset = (url) =>
	url.pathname.startsWith('/assets/suite/unified/') &&
	!/current\.json$/.test(url.pathname) &&
	!url.pathname.endsWith('.map')
export const isEngineManifest = (url) => url.pathname.startsWith('/assets/suite/unified/') && /current\.json$/.test(url.pathname)
export const isPdfcraftAsset = (url) => url.pathname.startsWith('/assets/suite/frontend/pdfcraft/')

// Read APIs for every app, not just Slides. Only GET reaches the worker; the
// response is always network-first online and a cached copy is the offline
// fallback. AI calls and file bytes have their own paths and are excluded.
const isSuiteApi = (url) =>
	url.pathname.startsWith('/api/method/suite.') &&
	!url.pathname.startsWith('/api/method/suite.suite_core.api.ai.') &&
	!url.pathname.startsWith('/api/method/suite.drive.api.files.get_file_content')

const isSlidesPath = (pathname) => pathname === '/slides' || pathname.startsWith('/slides/')

// the bundle path is shared by every suite app; the referrer is the requesting
// page's url and is the only ownership signal available before respondWith
const isFromSlidesPage = (request) => {
	if (!request.referrer) return false
	return isSlidesPath(new URL(request.referrer).pathname)
}

// the page reports itself ('entered' | 'left') because the referrer alone
// misleads both ways: a switch out of slides imports the next app's graph before
// the url changes, and a font requested by a stylesheet carries the stylesheet's url
const isSlidesClient = (request, clientState) => {
	if (clientState === 'entered') return true
	return isFromSlidesPage(request) && clientState !== 'left'
}

// the pin action stores the shell through the same route
const isShell = (request, url) =>
	isSlidesPath(url.pathname) &&
	(request.mode === 'navigate' || request.headers.get(PIN_HEADER) === 'shell')

// every SPA route serves the same suite.html document, so navigations to any
// of them are served the cached shell when offline (the slides shell above is
// the same document, cached for its own pinned flow and left as it is)
const SUITE_PATHS = [
	'/',
	'/suite',
	'/drive',
	'/mail',
	'/calendar',
	'/meet',
	'/admin',
	'/forms',
	'/writer',
	'/sheets',
	'/pdf',
	'/f',
]
const isSuiteShell = (request, url) =>
	request.mode === 'navigate' &&
	SUITE_PATHS.some((base) =>
		base === '/' ? url.pathname === '/' : url.pathname === base || url.pathname.startsWith(base + '/'),
	)

// the fingerprinted bundle under frontend is shared by every suite app, so a
// cached bundle asset is safe to serve for any client (it is content-hashed
// and stores no user data)
const isSuiteAsset = (url) =>
	url.pathname.startsWith('/assets/suite/frontend/') && !url.pathname.endsWith('.map')

// file bytes: Drive serves them from the raw file routes, and the editor's
// download link uses the content endpoint — both are plain GETs whose bodies
// are the file itself, keyed by the full url
export const isFileContent = (url) =>
	url.pathname.startsWith('/private/files/') ||
	url.pathname.startsWith('/files/') ||
	url.pathname === '/api/method/suite.drive.api.files.get_file_content'

// cap one cached file at 50 MB; bigger blobs stay network-only
export const MAX_FILE_CACHE_BYTES = 50 * 1024 * 1024

export const getRequestType = (request, clientState) => {
	const url = new URL(request.url)
	if (isShell(request, url)) return 'shell'
	// nothing outside slides requests these urls, so they need no client check
	if (isMedia(url)) return 'media'
	if (isSlidesStatic(url)) return 'asset'
	if (isEngineManifest(url)) return 'manifest'
	if (isEngineAsset(url) || isPdfcraftAsset(url)) return 'asset'
	// everything below serves every app in the suite, not just slides
	if (isSuiteShell(request, url)) return 'suite-shell'
	if (isSuiteAsset(url)) return 'asset'
	if (isFileContent(url)) return 'file'
	if (isBundleAsset(url)) return 'asset'
	if (isSuiteApi(url)) return 'api'
	if (!isSlidesClient(request, clientState)) return 'other'
	if (isAPI(url) || isPresentationDoc(url)) return 'api'
	return 'other'
}

export const isMediaContentType = (response) => {
	const contentType = response.headers.get('Content-Type') || ''
	return ['image/', 'video/'].some((ct) => contentType.startsWith(ct))
}

export const isCacheable = (type, response) => {
	const contentType = response.headers.get('Content-Type') || ''
	if (type === 'media') return isMediaContentType(response)
	if (type === 'file') {
		// a login or error page stored under a file key would be replayed as the
		// file, and a huge blob would crowd out everything else
		if (response.redirected || contentType.startsWith('text/html')) return false
		const length = Number(response.headers.get('Content-Length') || 0)
		return Number.isNaN(length) ? true : length <= MAX_FILE_CACHE_BYTES
	}
	// a login or 404 page stored under an asset key would be replayed as the asset
	if (type === 'asset') {
		return !response.redirected && !contentType.startsWith('text/html')
	}
	// a login redirect or the logged-out shell would be replayed offline as the app
	if (type === 'shell' || type === 'suite-shell') {
		return (
			!response.redirected &&
			contentType.startsWith('text/html') &&
			!response.headers.has(GUEST_HEADER)
		)
	}
	// a redirected or HTML body under an API key would be replayed as data
	return !response.redirected && contentType.includes('application/json')
}
