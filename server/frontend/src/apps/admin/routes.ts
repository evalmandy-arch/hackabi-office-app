import type { RouteRecordRaw } from 'vue-router'

/**
 * Admin route module - mounted by the suite router under '/admin'.
 * One page: the console. Whether it may be opened at all is decided by the
 * router guard (is_desk_admin) and, authoritatively, by the API behind it.
 */
export const routes: RouteRecordRaw[] = [
  {
    path: '',
    name: 'admin-home',
    component: () => import('@/apps/admin/pages/AdminHome.vue'),
  },
]
