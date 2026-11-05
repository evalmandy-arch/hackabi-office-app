import type { RouteRecordRaw } from 'vue-router'

/**
 * Rooms route module — mounted by the suite router under the '/rooms' prefix.
 * Paths are RELATIVE to '/rooms' (the empty path is the room list). Route names
 * are namespaced `rooms-*` to avoid collisions in the single suite router.
 */
export const routes: RouteRecordRaw[] = [
  {
    path: '',
    name: 'rooms-home',
    component: () => import('@/apps/rooms/pages/RoomsHome.vue'),
  },
  {
    path: ':roomId',
    name: 'rooms-room',
    component: () => import('@/apps/rooms/pages/RoomView.vue'),
  },
]
