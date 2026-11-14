import type { RouteRecordRaw } from 'vue-router'
import HomeView from '../views/HomeView.vue'
import WriterView from '../views/WriterView.vue'
import SheetsView from '../views/SheetsView.vue'
import SignView from '../views/SignView.vue'
import CanvasView from '../views/CanvasView.vue'

export const routes: RouteRecordRaw[] = [
  { path: '/', component: HomeView },
  { path: '/writer/:id?', component: WriterView },
  { path: '/sheets/:id?', component: SheetsView },
  { path: '/sign', component: SignView },
  { path: '/canvas', component: CanvasView }
]
