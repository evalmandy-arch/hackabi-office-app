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
    // Sheets' own listing: native Sheet documents, which are the ones the
    // collaborative editor (`:id` below) opens. Spreadsheet files that live in
    // Drive - uploads and .xlsx imports - are listed in Drive, and open in the
    // OpenCalc engine from there; the home links across so neither list hides
    // the other.
    component: () => import('@/apps/sheets/pages/Home.vue'),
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
    // site at /assets/suite/unified/xlsx/). Own route name, next to the
    // listing, while the engine proves itself against real workbooks.
    path: 'xlsx/:id/:slug?',
    name: 'sheets-open-calc',
    component: () => import('@/apps/sheets/pages/OpenCalcSheet.vue'),
    props: true,
  },
]
