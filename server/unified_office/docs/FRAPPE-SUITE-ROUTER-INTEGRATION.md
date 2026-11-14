# Native Frappe Suite router and registry integration

Target base: `frappe/suite` commit `2a50bee8b8e59068ebb6408e25d45a75e727ec5b`. This note describes the exact route architecture observed in that revision.

## Do not create a parallel router or shell

- `frontend/src/App.vue` mounts `SuiteLayout` and `<router-view />`.
- `frontend/src/shell/SuiteLayout.vue` owns global shell-level UX, command palette, theme integration and install prompt.
- `frontend/src/shell/AppContainer.vue` is the per-app container used for app route groups.
- `frontend/src/apps/registry.ts` defines the launcher/app prefix registry (`SUITE_APPS`).
- `frontend/src/router/index.ts` imports each app's routes, builds `appRoutes`, generates route groups from `SUITE_APPS`, and declares optional lazy `appRuntimeLoaders`.

Adding a registry entry alone does not register routes. Four changes must agree:

1. Add the new app's brand asset/import and `{ id, name, prefix, logo }` entry to `frontend/src/apps/registry.ts`. Only set `pwa: true` after a tested phone layout exists.
2. Create `frontend/src/apps/<id>/routes.ts`, using route paths relative to the app prefix. Lazy-load page components. Use namespaced route names.
3. Import the routes in `frontend/src/router/index.ts` and add the route array to `appRoutes`. The router's `appGroups` map will then attach it under the prefix from the registry.
4. If the app requires lifecycle behavior, add a `appRuntimeLoaders` entry and the `runtime.ts` module. Do not add a no-op runtime just for symmetry.

The app-level router can include a local layout, but it must not recreate global Suite navigation, identity, command palette or theme controls. Use the outer Suite shell. Use `FrappeUIProvider` only where the existing app pattern requires a local provider/dialog host (Writer's `WriterLayout.vue` is a reference).

## Proposed app IDs

| App ID | Prefix | Initial route children | Runtime in first integration? |
|---|---|---|---|
| `sign` | `/sign` | envelope list, create, detail, signing template, verification | yes, only for sign-service session and lifecycle |
| `pdf` | `/pdf` | PDF home, file editor, convert, OCR, verify | optional; add when service bootstrap exists |
| `pages` | `/pages` | page list, page editor | no |
| `canvas` | `/canvas` | canvas list, canvas workspace | no; add only after BlockSuite bundle selected |

Do not add new app routes for Mail, Calendar, Drive, Meet, Writer, Sheets or Slides: they already exist. Integrate editor engines inside their existing route trees.

## Minimal route-module pattern

```ts
import type { RouteRecordRaw } from 'vue-router'

export const routes: RouteRecordRaw[] = [
  {
    path: '',
    name: 'sign-home',
    component: () => import('@/apps/sign/pages/Envelopes.vue'),
  },
  {
    path: 'envelope/:id',
    name: 'sign-envelope',
    component: () => import('@/apps/sign/pages/Envelope.vue'),
    props: true,
  },
]
```

The route group is already mounted under `/sign` by `appGroups`; do not repeat `/sign` in the child paths. Use the existing router auth guard and `allowGuest` meta only for explicitly reviewed public signing-link routes. Public signing URLs must have separate, unguessable, revocable recipient tokens and must not expose Frappe session cookies or document-wide Drive tokens.

## Native shell rules

- Reuse Suite route metadata, document title, favicon, theme and app container.
- Reuse `frappe-ui` from the Suite's pinned Git submodule. Do not install a second Frappe UI version.
- Keep large editor bundles lazy and code-split.
- Reuse Suite's user boot/session store and permission APIs.
- No editor may supply its own login page, file browser, storage credentials or tenant context.
- Add command-palette entries through the existing root store registration pattern.
- Add phone-app switcher/install flags only after mobile layout is tested. Suite is one PWA, not a separate PWA per module.

## Special compatibility issues

- Writer's existing `WriterLayout.vue` wraps the child route in `FrappeUIProvider` and `FDialogs`; follow it for editor-specific dialogs without nesting another full product shell.
- Sheets currently has a blocker under 720px. Remove it only after adding tested touch selection, formula entry, virtualized grid scroll and context-menu behavior.
- Casual Docs is React-based. Keep React isolated in a lazy bundle mounted into the existing Writer route; the upstream Vue wrapper currently throws because its `renderAsync` implementation is a stub.
- Casual Sheets and Casual Slides depend on different Univer fork versions. Keep them separate initially; do not merge them into Suite's single dependency graph until the versions are aligned and regression-tested.
