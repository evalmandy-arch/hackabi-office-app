// shared by the service worker, so nothing here may import app modules
export const MEDIA_CACHE_NAME = 'slides-media'
export const API_CACHE_NAME = 'slides-api'
// Engine host scripts and the AI dock are patched in place at the same URL;
// bump this name when they change so browsers do not keep the old modules for
// the cache's full 30-day lifetime.
// The revocation key carries the release version (injected by Vite at build
// time) and never a tenant id: one artifact serves every tenant.
const RELEASE =
  typeof __RELEASE_VERSION__ !== 'undefined' ? __RELEASE_VERSION__ : 'dev'
export const ASSETS_CACHE_NAME = 'slides-assets-' + RELEASE
// Any versioned asset cache that is not the current one is dropped on activate.
// Without this, a browser that kept an old service worker keeps serving the
// old router chunks (including the removed native editors).
export const LEGACY_ASSET_CACHE_PATTERN = /^slides-assets(?:-[\w.-]+)?$/
export const SHELL_CACHE_NAME = 'slides-shell'
export const PINNED_CACHE_NAME = 'slides-pinned'

// suite-wide caches (added so the whole app opens offline, not just slides):
// the app shell serves every SPA route from one browser document, so every
// navigation's HTML is stored under a single fixed key; files holds opened
// file bytes so they stay openable offline.
export const SUITE_SHELL_CACHE_NAME = 'suite-shell'
export const SUITE_SHELL_KEY = '/suite'
export const FILES_CACHE_NAME = 'suite-files'

export const PIN_HEADER = 'x-slides-pin'

// localStorage: one offline copy record per presentation
export const RECORD_PREFIX = 'slides-offline-copy:'

// indexedDB: the unsynced drafts, one record per presentation
export const DRAFTS_DB_NAME = 'slides-db'

// everything but the bundle, which is public and identical for every user
export const USER_CACHE_NAMES = [
	SHELL_CACHE_NAME,
	API_CACHE_NAME,
	MEDIA_CACHE_NAME,
	PINNED_CACHE_NAME,
	// per-user too: the suite shell carries the signed-in session, and the
	// files cache holds this user's documents
	SUITE_SHELL_CACHE_NAME,
	FILES_CACHE_NAME,
]
