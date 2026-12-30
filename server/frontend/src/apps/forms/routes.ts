import type { RouteRecordRaw } from 'vue-router'

/**
 * Forms route module — mounted by the suite router under the '/forms' prefix.
 * Paths are RELATIVE to '/forms'. Route names are namespaced `forms-*`.
 */
export const routes: RouteRecordRaw[] = [
  {
    path: '',
    name: 'forms-home',
    component: () => import('@/apps/forms/pages/FormsHome.vue'),
  },
  {
    path: 'new',
    name: 'forms-builder',
    component: () => import('@/apps/forms/pages/FormBuilder.vue'),
  },
  {
    path: ':formName/edit',
    name: 'forms-builder-edit',
    component: () => import('@/apps/forms/pages/FormBuilder.vue'),
  },
  {
    path: ':formName/responses',
    name: 'forms-responses',
    component: () => import('@/apps/forms/pages/FormResponses.vue'),
  },
  {
    path: ':formName',
    name: 'forms-form',
    component: () => import('@/apps/forms/pages/FormView.vue'),
  },
]
