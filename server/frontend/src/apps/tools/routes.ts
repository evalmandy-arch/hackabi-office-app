import type { RouteRecordRaw } from 'vue-router'

/** Tools is the single Suite home for PDF organization, editing, privacy and
 * conversion. The former /converter app is folded in here. */
export const routes: RouteRecordRaw[] = [
  {
    path: '',
    name: 'tools-home',
    component: () => import('@/apps/tools/pages/ToolsHome.vue'),
  },
]
