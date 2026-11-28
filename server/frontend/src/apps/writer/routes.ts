import type { RouteRecordRaw } from 'vue-router'

/**
 * Writer route module — mounted by the suite router under the '/writer' prefix.
 * Paths are RELATIVE to '/writer' (no leading slash; the empty-path child '' is
 * the app index). Route names are namespaced `writer-*` to avoid collisions in
 * the single suite router.
 *
 * All routes nest under WriterLayout, which provides the writer-local `inIframe`
 * injection, applies the persisted theme, and wraps views in FrappeUIProvider +
 * the FDialogs host.
 *
 * `writer-document` is marked `meta.allowGuest` so the suite's auth guard lets
 * guests reach shared documents.
 */
export const routes: RouteRecordRaw[] = [
  {
    path: '',
    component: () => import('@/apps/writer/pages/WriterLayout.vue'),
    children: [
      {
        path: '',
        name: 'writer-home',
        // The Writer index is the engine's own File page, backed by Drive.
        // Drive remains the single source of truth: the engine lists/opens
        // files through the host bridge rather than a separate document store.
        component: () => import('@/apps/writer/pages/OpenDocDocumentOffice.vue'),
        props: { id: '', slug: '' },
        meta: { documentPage: true },
      },
      {
        // The native Writer Document editor is gone. Old links keep working by
        // opening the same Drive file in OpenDoc instead.
        path: 'w/:id/:slug?',
        redirect: (route) => ({
          name: 'writer-docx',
          params: { id: route.params.id, slug: route.params.slug },
          query: route.query,
        }),
      },
      {
        // DOCX files opened with the OpenDoc engine over the shared
        // `suiteOffice` transport (same as Present).
        path: 'docx/:id/:slug?',
        name: 'writer-docx',
        component: () => import('@/apps/writer/pages/OpenDocDocumentOffice.vue'),
        props: true,
        meta: { documentPage: true },
      },
    ],
  },
]
