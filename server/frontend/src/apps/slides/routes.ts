import type { RouteLocationNormalized, RouteRecordRaw } from 'vue-router'

/**
 * Slides route module — mounted by the suite router under the '/slides' prefix.
 *
 * OpenPresent is the only editor now. The old native Presentation routes stay
 * as redirects so saved links and Drive favourites still open the same deck in
 * the WASM engine instead of a removed editor.
 */
const toOpenPresent = (route: RouteLocationNormalized) => ({
  name: 'slides-open-present',
  params: { id: String(route.params.presentationId || route.params.id || '') },
  query: route.query,
})

export const routes: RouteRecordRaw[] = [
  {
    path: '',
    name: 'slides-home',
    component: () => import('@/apps/slides/pages/OpenPresentHome.vue'),
  },
  {
    path: 'pptx/:id/:slug?',
    name: 'slides-open-present',
    component: () => import('@/apps/slides/pages/OpenPresentDeck.vue'),
    props: true,
    meta: { documentPage: true, allowGuest: true },
  },
  { path: 'presentation/new', redirect: { name: 'slides-home' } },
  {
    path: 'presentation/:presentationId/:slug?',
    redirect: toOpenPresent,
  },
  {
    path: 'view/:presentationId/:slug?',
    redirect: toOpenPresent,
  },
  {
    path: 'slideshow/:presentationId/:slug?',
    redirect: toOpenPresent,
  },
  { path: 'not-permitted', redirect: { name: 'slides-home' } },
]
