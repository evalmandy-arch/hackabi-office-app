import type { RouteRecordRaw } from 'vue-router'

/** One PDF engine for the Suite: organize, edit, privacy and conversion.
 * The former /converter app was removed; all of its work happens here. */
export const routes: RouteRecordRaw[] = [
  {
    path: '',
    name: 'pdf-home',
    component: () => import('@/apps/pdf/pages/PdfHome.vue'),
  },
]
