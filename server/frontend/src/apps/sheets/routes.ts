import type { RouteRecordRaw } from 'vue-router'

/**
 * Sheets route module — mounted by the suite router under the '/sheets' prefix.
 *
 *   ''       -> sheets-home    (the listing)
 *   ':id'    -> sheets-editor  (the editor; 'new' creates a sheet)
 *
 * Paths are RELATIVE to '/sheets' (no leading slash; '' is the app index).
 * Route names are namespaced `sheets-*` to avoid collisions in the single suite
 * router. Views are lazy so the heavy editor deps (xlsx, echarts, yjs) stay
 * code-split out of the shared shell bundle.
 */
export const routes: RouteRecordRaw[] = [
  {
    path: '',
    name: 'sheets-home',
    // The Sheets index is the spreadsheet files in Drive, not a separate list.
    component: () => import('@/apps/drive/pages/OfficeHome.vue'),
    props: { kind: 'cell', title: 'Sheets' },
  },
  {
    path: 'trash',
    name: 'sheets-trash',
    component: () => import('@/apps/sheets/pages/Trash.vue'),
  },
  {
    path: ':id',
    name: 'sheets-editor',
    component: () => import('@/apps/sheets/pages/SheetEditor.vue'),
    props: true,
  },
  {
    // XLSX workbooks opened with the OpenCalc engine (owned Rust/WASM static
    // site at /assets/suite/unified/xlsx/). Kept as its own route, next to
    // `/office`, while the engine proves itself against real workbooks — the
    // same arrangement Writer has with OpenDoc.
    path: 'xlsx/:id/:slug?',
    name: 'sheets-open-calc',
    component: () => import('@/apps/sheets/pages/OpenCalcSheet.vue'),
    props: true,
  },
]
