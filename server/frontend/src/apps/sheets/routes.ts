import type { RouteRecordRaw } from 'vue-router'

/**
 * Sheets route module — mounted by the suite router under the '/sheets' prefix.
 * OpenCalc is the only editor. The bare `:id` route is kept as a redirect so
 * saved links still open the workbook in the WASM engine.
 */
export const routes: RouteRecordRaw[] = [
  {
    path: '',
    name: 'sheets-home',
    component: () => import('@/apps/sheets/pages/OpenCalcHome.vue'),
  },
  {
    path: 'xlsx/:id/:slug?',
    name: 'sheets-open-calc',
    component: () => import('@/apps/sheets/pages/OpenCalcSheet.vue'),
    props: true,
    meta: { documentPage: true, allowGuest: true },
  },
  { path: 'new', redirect: { name: 'sheets-home' } },
  {
    path: ':id/:slug?',
    redirect: (route) => ({
      name: 'sheets-open-calc',
      params: { id: route.params.id, slug: route.params.slug },
      query: route.query,
    }),
  },
]
