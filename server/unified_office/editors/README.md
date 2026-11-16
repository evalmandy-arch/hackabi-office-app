# Editor bundles

Each directory here is an independent editor host bundle: it compiles an
upstream editor (Casual Docs, Casual Sheets, Casual Slides) into one ESM module
that exports `mount({ container, session, transport, emit })` and is loaded by
Suite through `frontend/src/bridges/loadIsolatedBundle.ts`. See
`frontend/src/bridges/editorHost.ts` for the contract itself: the bundle never
sees a cookie, only bytes in and bytes out through `transport`.

Why separate bundles:

- Casual Docs is React 19 + ProseMirror; Suite is Vue 3.
- Casual Sheets and Casual Slides pin different Univer forks (0.25 / 0.24).
- Mixing these into the Suite dependency graph breaks tokens, command
  registries and builds.

The bundles are built from the exact commits in
`server/unified_office/upstreams/upstreams.lock.json`. Nothing here vendors
upstream source into git; `scripts/build-editor-bundles.sh` fetches it.

Output goes to `server/suite/public/unified/<id>/` so the existing static cache
router serves it, and so the artifact that already ships to the image carries
the bundles without a second upload.
