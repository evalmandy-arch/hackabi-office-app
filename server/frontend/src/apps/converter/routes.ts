import type { RouteRecordRaw } from 'vue-router'

/**
 * Converter route module - mounted by the suite router under '/converter'.
 * One screen: choose files, choose an output format, convert. Files are
 * uploaded to Drive first, so the result sits next to its source.
 */
export const routes: RouteRecordRaw[] = [
  {
    path: '',
    name: 'converter-home',
    component: () => import('@/apps/converter/pages/ConverterHome.vue'),
  },
]
