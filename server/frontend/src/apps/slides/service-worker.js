import { createPartialResponse } from 'workbox-range-requests'

import { canonicalMediaKey } from './utils/canonicalMediaKey'
import {
	getRequestType,
	isBundleAsset,
	isEngineAsset,
	isPdfcraftAsset,
	isCacheable,
} from './utils/slidesRequests'
import {
	MEDIA_CACHE_NAME,
	API_CACHE_NAME,
	ASSETS_CACHE_NAME,
	SHELL_CACHE_NAME,
	SUITE_SHELL_CACHE_NAME,
	SUITE_SHELL_KEY,
	FILES_CACHE_NAME,
	// outside CACHE_MAX_AGE: a pinned copy must survive the sweep
	PINNED_CACHE_NAME,
	PIN_HEADER,
	LEGACY_ASSET_CACHE_PATTERN,
} from './utils/slidesCaches'

// one document serves every slides url, so the entry has a fixed key
const SHELL_CACHE_KEY = '/slides'

// opened file bytes are personal data with a short memory: keep at most this
// many of them, so an offline disk fills with recent files, not old ones
const FILES_CACHE_MAX_ENTRIES = 200

const DAY = 24 * 60 * 60 * 1000

// membership is what makes a cache expiring; the sweep reads straight off this
const CACHE_MAX_AGE = {
	[MEDIA_CACHE_NAME]: DAY,
	[API_CACHE_NAME]: DAY,
	[ASSETS_CACHE_NAME]: 30 * DAY,
	[SUITE_SHELL_CACHE_NAME]: 30 * DAY,
	[FILES_CACHE_NAME]: 7 * DAY,
}

self.addEventListener('install', () => {
	self.skipWaiting()
})

// a broken cache degrades to "no service worker", never "no slides"
const openCache = (name) => caches.open(name).catch(() => null)
const matchCache = (cache, request) => cache.match(request).catch(() => null)

const cleanupOldCacheEntry = async (cache, request, response, maxAge) => {
	const now = Date.now()

	const cachedTimeHeader = response.headers.get('x-cached-time')
	if (!cachedTimeHeader) return

	const cachedTime = parseInt(cachedTimeHeader, 10)
	if (isNaN(cachedTime)) return

	const age = now - cachedTime

	if (age > maxAge) {
		await cache.delete(request)
	}
}

const cleanupOldCacheEntries = async (name, maxAge) => {
	const cache = await openCache(name)
	if (!cache) return

	for (const request of await cache.keys()) {
		const response = await matchCache(cache, request)
		if (!response) continue

		await cleanupOldCacheEntry(cache, request, response, maxAge)
	}
}

// opened file bytes grow with every file, so the file cache also needs a
// count cap: keep the newest entries and drop the oldest
const trimFilesCache = async () => {
	const cache = await openCache(FILES_CACHE_NAME)
	if (!cache) return

	const keys = await cache.keys()
	if (keys.length <= FILES_CACHE_MAX_ENTRIES) return

	const stamped = []
	for (const request of keys) {
		const response = await matchCache(cache, request)
		const cachedAt = parseInt(response && response.headers.get('x-cached-time'), 10)
		stamped.push([Number.isNaN(cachedAt) ? 0 : cachedAt, request])
	}
	stamped.sort((a, b) => a[0] - b[0])
	for (const entry of stamped.slice(0, stamped.length - FILES_CACHE_MAX_ENTRIES)) {
		await cache.delete(entry[1])
	}
}

const handleSWActivate = async () => {
	// this takes control of all client pages that are already open
	await self.clients.claim()

	// A new release ships a new versioned registration URL. Clear old asset
	// caches and navigation shells so a client cannot keep running the previous
	// build (which may contain editors that were intentionally removed).
	const keepShell = new Set([SHELL_CACHE_NAME, SUITE_SHELL_CACHE_NAME])
	for (const name of await caches.keys()) {
		if (name === ASSETS_CACHE_NAME) continue
		if (LEGACY_ASSET_CACHE_PATTERN.test(name) || keepShell.has(name)) {
			await caches.delete(name).catch(() => {})
		}
	}

	// stable-path engine assets (pptx/xlsx) are cache-first; dropping the old
	// asset cache is what actually delivers a patched dock to an existing user.
	// a failed sweep must not block activation
	await Promise.all(
		Object.entries(CACHE_MAX_AGE).map(([name, maxAge]) =>
			cleanupOldCacheEntries(name, maxAge).catch(() => {}),
		),
	)
	await trimFilesCache().catch(() => {})
}

self.addEventListener('activate', (event) => {
	event.waitUntil(handleSWActivate())
})

const getModifiedResponse = (response, type) => {
	const responseToCache = response.clone()
	const headers = new Headers(responseToCache.headers)
	headers.set('x-cached-time', Date.now().toString())
	// matched by a fixed key, so nothing may make the hit conditional
	if (type === 'shell') headers.delete('Vary')

	return new Response(responseToCache.body, {
		status: responseToCache.status,
		statusText: responseToCache.statusText,
		headers: headers,
	})
}

// what each open page last said it is, see getRequestType
const slidesClientState = new Map()

const forgetClosedClients = async () => {
	const clients = await self.clients.matchAll({ type: 'window' })
	const open = new Set(clients.map((client) => client.id))
	for (const clientId of slidesClientState.keys()) {
		if (!open.has(clientId)) slidesClientState.delete(clientId)
	}
}

self.addEventListener('message', (event) => {
	const clientId = event.source?.id
	if (!clientId) return
	if (event.data === 'slides-entered') slidesClientState.set(clientId, 'entered')
	if (event.data === 'slides-left') slidesClientState.set(clientId, 'left')
	// the page waits for this before it loads the next route
	event.ports[0]?.postMessage(true)
	event.waitUntil(forgetClosedClients().catch(() => {}))
})

const addCacheEntry = async (type, cache, request, response) => {
	if (!isCacheable(type, response)) return

	// clone response and add cache timestamp header
	const modifiedResponse = getModifiedResponse(response, type)
	const key = type === 'shell' ? SHELL_CACHE_KEY : request
	await cache.put(key, modifiedResponse)
}

const fetchAndCache = async (event, type, cache) => {
	const response = await fetch(event.request)
	if (response.ok && response.status === 200) {
		const written = addCacheEntry(type, cache, event.request, response).catch((err) => {
			console.warn('Slides SW cache write failed:', err)
		})
		// don't block the response on the cache write
		event.waitUntil(written)
	}
	return response
}

// network-first: serve the live response (preserving its real headers) and fall
// back to cache only when the network fails; with nothing stored the error surfaces
const networkFirst = async (event, type, cache, key = event.request) => {
	const network = fetchAndCache(event, type, cache)
	try {
		return await network
	} catch {}

	const cached = await matchCache(cache, key)
	if (!cached) return network

	return cached
}

// the cache holds whole bodies, so a seek is sliced out of the stored 200
const rangeFromCache = async (event, cached) => {
	const partial = await createPartialResponse(event.request, cached)
	// an unsatisfiable range shouldn't beat a working network
	if (partial.status === 416) return fetch(event.request)
	return partial
}

const respondFromCache = (event, cached) =>
	event.request.headers.has('range') ? rangeFromCache(event, cached) : cached

// serve the stored copy at once and refresh it behind the page
const staleWhileRevalidate = async (event, cache) => {
	const cached = await matchCache(cache, event.request)
	const network = fetchAndCache(event, 'asset', cache)
	if (!cached) return network

	event.waitUntil(network.catch(() => {}))
	return cached
}

const cacheFirst = async (event, type, cache) => {
	const cached = await matchCache(cache, event.request)
	if (cached) return respondFromCache(event, cached)
	return fetchAndCache(event, type, cache)
}

// match, not open: never create the cache for a user who doesn't pin
const matchPinned = (request) => {
	const key = canonicalMediaKey(request.url)
	if (key) return caches.match(key, { cacheName: PINNED_CACHE_NAME }).catch(() => null)

	// The load-path API reads of a pinned presentation live here too. The
	// expiring API cache can drop them after a day, but a pinned copy promises
	// the presentation still opens offline.
	const url = new URL(request.url)
	if (url.pathname.startsWith('/api/method/')) {
		return caches.match(request.url, { cacheName: PINNED_CACHE_NAME }).catch(() => null)
	}
	return null
}

const getPinnedResponse = async (event) => {
	const pinned = await matchPinned(event.request)
	return pinned ? respondFromCache(event, pinned) : null
}

// a pin is a request to present without the network, so it wins even online;
// the user-switch clear and unpinning are what bound it
const getMediaResponse = async (event) => {
	// the pin action stores the body itself
	if (event.request.headers.has(PIN_HEADER)) return fetch(event.request)

	const pinned = await getPinnedResponse(event)
	if (pinned) return pinned

	const cache = await openCache(MEDIA_CACHE_NAME)
	return cache ? cacheFirst(event, 'media', cache) : fetch(event.request)
}

const getAssetResponse = async (event, url) => {
	const cache = await openCache(ASSETS_CACHE_NAME)
	if (!cache) return fetch(event.request)

	if (isBundleAsset(url) || isEngineAsset(url) || isPdfcraftAsset(url)) {
		return cacheFirst(event, 'asset', cache)
	}
	return staleWhileRevalidate(event, cache)
}

const getShellResponse = async (event) => {
	const cache = await openCache(SHELL_CACHE_NAME)
	if (!cache) return fetch(event.request)

	return networkFirst(event, 'shell', cache, SHELL_CACHE_KEY)
}

// every SPA route serves the same suite.html, so navigations anywhere in the
// suite land on one stored copy when the network is gone
const getSuiteShellResponse = async (event) => {
	const cache = await openCache(SUITE_SHELL_CACHE_NAME)
	if (!cache) return fetch(event.request)

	return networkFirst(event, 'suite-shell', cache, SUITE_SHELL_KEY)
}

// opened file bytes: go to the network first (a file edited online must not
// serve its old bytes), fall back to the stored copy when offline. Seeks
// slice out of the stored body, so PDFs and video keep their targets.
const getFileResponse = async (event) => {
	const cache = await openCache(FILES_CACHE_NAME)
	if (!cache) return fetch(event.request)

	const network = fetchAndCache(event, 'file', cache)
	try {
		return await network
	} catch {
		const cached = await matchCache(cache, event.request)
		if (!cached) return network
		return respondFromCache(event, cached)
	}
}

const getResponseForRequest = async (event, type, url) => {
	if (type === 'media') return getMediaResponse(event)
	if (type === 'asset') return getAssetResponse(event, url)
	if (type === 'manifest') {
		// current.json is stable while the build id inside it changes: refresh
		// it online, but let an offline page still find the last known build.
		const cache = await openCache(ASSETS_CACHE_NAME)
		return cache ? networkFirst(event, 'asset', cache) : fetch(event.request)
	}
	if (type === 'shell') return getShellResponse(event)
	if (type === 'suite-shell') return getSuiteShellResponse(event)
	if (type === 'file') return getFileResponse(event)

	const pinned = await getPinnedResponse(event)
	if (pinned) return pinned

	const cache = await openCache(API_CACHE_NAME)
	if (!cache) return fetch(event.request)

	return networkFirst(event, 'api', cache)
}

// respondWith must be called synchronously, so nothing here may await
self.addEventListener('fetch', (event) => {
	const request = event.request
	const url = new URL(request.url)

	if (request.method !== 'GET' || url.origin !== self.location.origin) return

	const requestType = getRequestType(request, slidesClientState.get(event.clientId))
	if (requestType === 'other') return

	event.respondWith(getResponseForRequest(event, requestType, url))
})
