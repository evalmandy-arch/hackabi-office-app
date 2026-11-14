# One frontend across web, desktop and mobile

## Web (primary)

Use the existing `frappe/suite/frontend` Vue 3/Vite app, Frappe UI submodule and router. All editor elements are lazy-loaded only when a route opens. Existing Suite PWA/service worker behavior remains the web baseline.

## Desktop (reuse Casual Desktop)

Source: `CasualOffice/desktop/apps/shell/`, `apps/shell/src-tauri/` (Tauri 2, Apache-2.0).

Reuse: file dialog, scoped filesystem operations, per-document windows, updater, platform menu/tray/native commands and packaging patterns.

Adapt: replace the local-only shell state with a server profile/session against a Frappe tenant; use OAuth/OIDC or a narrowly scoped token exchange; secure tokens in OS keychain; read/write via Drive APIs; register file associations; add offline download cache + revision queue; show merge conflicts instead of overwriting.

Do not reuse the Casual Desktop product launcher UI as a second workspace. Load the Suite frontend and open existing Suite routes.

## Mobile (reuse Capacitor patterns)

AFFiNE has explicit Capacitor apps at `packages/frontend/apps/android`, `ios`, `mobile`, `mobile-shared` (Capacitor 8, React 19, imports AFFiNE core). Reuse only generic native configuration/plugin patterns and any files whose license is verified for the exact path. Do not copy the whole AFFiNE app/core/backend.

Build the Suite Vue frontend as the bundled web layer for Capacitor 8. It must connect to a selected Frappe tenant and support secure storage, push notifications, deep links, share sheet, camera scan/OCR, file chooser, local downloads, keyboard/safe-area handling and background sync.

## Mobile UX priority

1. Drive browse/search/share/upload and file previews.
2. Mail and Calendar (already flagged PWA-installable in Suite registry).
3. PDF view, annotate, fill and sign.
4. Writer review/comment/quick edit.
5. Sheets phone mode: formula bar, selection, navigation, formatting and common formulas. Do not simply display desktop grid at 360px.
6. Slides present/review mode; full layout editing can be tablet-first.
7. Offline selected files and queued edits with explicit conflict UI.

Current Suite Sheets route displays a mobile blocker below 720px. Remove it only after touch selection, virtualized grid, formula entry, keyboard, copy/paste, accessibility and perf tests pass.

## One interaction contract

Platform wrappers provide capabilities (files, share, notifications, keychain, camera); they do not own separate business logic or document schemas. All client operations call the same Frappe APIs and share the same document IDs/revisions.


## Umo mobile note

The inspected `umodoc/editor` README describes a separate Umo Editor Mobile product with a touch-first edit/save lifecycle, but this repository does not contain that mobile app source. Treat its mobile documentation/product as a UX reference only unless the vendor publishes an independently licensed source repository suitable for extraction. For Unified Office mobile, reuse the Suite frontend through Capacitor 8 and implement native file, share, scan, push and secure-storage integration; do not assume the desktop Umo component is touch-ready.
