# Home Office mobile

The Android build of **Home Office**. It is one Capacitor 8 binary around the
deployed Suite SPA at `https://office.hackabi.com/suite` — the site *is* the
app.

## Why it is a shell, not a bundled SPA

The Office engines cannot move into the app:

- **Writer** runs OpenDoc (Rust→WASM) from
  `/assets/suite/unified/docx/` and saves bytes through the host-I/O bridge
  (`?hostIo=1`). That contract is bound to the site origin and to Drive's
  session, so a bundled copy would need a second file store and a second
  sign-in.
- **Sheets** is the in-house canvas engine with Yjs/Hocuspocus collaboration
  against the site.
- **Slides** is Frappe Slides plus a service worker rooted at the site.

`capacitor.config.json` therefore sets `server.url`. The app runs the exact
build the browser gets; shipping an app update is a server deploy, not a store
release, unless native code changes.

## Every app is its own destination

Each app in the workspace behaves like its own app — on web and on the phone:

- **On the web**, opening any app always goes to a **new browser tab**. That
  covers the launcher tiles, the sidebar/Apps menu, the phone app sheet, the
  command palette's "switch app" items, deep links and palette shortcuts
  (Compose mail, Start instant meet, New event, New sheet, New presentation).
  Whatever the current tab is doing is left alone.
- **On the phone (Android)**, each app opens as its own **task** — a separate
  card in Recents, with the app's name on it (`Home Office — Sheets`, say), its
  own WebView, the same origin, and one shared login session via the WebView's
  shared cookie store. Minimise it, switch to it and use it side by side with
  the rest, the same gesture as any other app on the phone.

The tasks are spawned by a single manifest entry,
`<activity android:name=".AppTaskActivity">`, with `launchMode="standard"` and
started with `FLAG_ACTIVITY_NEW_TASK | FLAG_ACTIVITY_MULTIPLE_TASK`, each task
pinned to a route and labelled through `ActivityManager.TaskDescription`. The
page's DownloadListener applies to them all (see `DownloadBridge`).

The window paints edge-to-edge on Android 15/16 (there is no opt-out on
Android 16), so `SuiteChrome.installEdgeToEdgeBars` fits the content between
the system bars itself — the book-ends are the window background (white) with
dark glyphs. Back is answered on the native side (`SuiteChrome.installBackGesture`):
step through the WebView's history, then minimise the launcher task or finish
the app task (the launcher is the task below), so back never dead-ends.
`capacitor.config.json` also sets `App.disableBackButtonHandler` so Capacitor's
JS-level back handler cannot consume the gesture before the native one sees it.

To test the new behaviour locally: open the launcher, tap each tile, and
confirm that each app opens in a new destination; switch via Recents in the
APK (or via tabs in the browser) and confirm two apps run side by side. There
is intentionally no separate iOS project today.

Evaluation and constraints: `server/unified_office/docs/CURRENT-ENGINES-MOBILE.md`,
`ENGINE-DECISION.md`, `MOBILE-DESKTOP-WEB.md`, `MOBILE-AUDIT.md`.

## What the shell adds

| Capability | Where |
|---|---|
| "Open with" for Office/PDF/image files | `android/app/src/main/AndroidManifest.xml` (`ACTION_VIEW`, `content` + `file`) |
| Share sheet (`ACTION_SEND`, `ACTION_SEND_MULTIPLE`) | same manifest |
| Upload shared files to Drive, then open the file | `SuiteNativePlugin.java` + `server/frontend/src/utils/native.ts` |
| Deep links (`hackabi://file/…`, `hackabi:///writer/docx/…`) | `src/utils/deepLink.ts` (tested), `App.appUrlOpen`, `App.getLaunchUrl` |
| Hardware back -> WebView history -> leave | SuiteChrome.installBackGesture (native) |
| Downloads with the session cookie | `MainActivity.java` `DownloadListener` + `SuiteNativePlugin.download` |
| Camera/mic for Meet, file chooser, safe areas | Capacitor's `BridgeWebChromeClient` + plugins |

The web layer stays authoritative for auth, routing, uploads and offline
behaviour (`server/frontend/src/utils/offline.js`). The shell only carries file
bytes and navigation intents across the native boundary.

### Native plugin contract

`SuiteNative` (Android, `android/app/src/main/java/com/hackabi/office/SuiteNativePlugin.java`):

```ts
pendingShare(): Promise<{ items: { name: string; uri: string }[] }>
uploadPending({ csrfToken }): Promise<{ uploaded: number; failed: number; files: { name: string; fileName: string }[]; error?: string }>
download({ url, fileName? }): Promise<{ id: number; fileName: string }>
openApp({ route, name?, title? }): Promise<void | undefined>   // task pinned to the route
// event
shareReceived -> { items: { name, uri }[] }   // a share that arrives while running
```

`uploadPending` posts multipart to `suite.drive.api.files.upload_file` — the
same whitelisted endpoint the web UI uses — with the WebView's cookie and
`X-Frappe-CSRF-Token`. It returns the created Drive file names so the web layer
can open the document (`/drive/f/<name>`) instead of dumping the user on a list.
It clears the intent only after the upload runs, so launching signed-out first
goes to `/login` and the file is still pending afterwards.

The web side is a no-op in a browser: `isNativeApp()` checks
`window.Capacitor.isNativePlatform()`. Nothing from `@capacitor/*` is imported
into the SPA bundle; the native runtime injects its bridge.

## Layout

```
mobile/
  capacitor.config.json     appId com.hackabi.office, appName "Home Office", server.url
  package.json              Capacitor 8 + 11 plugins
  www/index.html            fallback page when the tenant is unreachable at launch
  android/                  generated by `npx cap add android`, then customised:
    app/src/main/java/com/hackabi/office/
      MainActivity.java     plugin registration, new intents; download listener via DownloadBridge
      AppTaskActivity.java  a task per app: fresh activity, route extra, own label in Recents
      SuiteNativePlugin.java share/upload/download/openApp
      SuiteConfig.java      per-flavor origin (office vs desk) read from the packaged config
      DownloadBridge.java   shared <a download> handler, cookie + Downloads destination
    app/src/main/AndroidManifest.xml
```

`ios/` and the copies under `android/app/src/main/assets/` are generated by
`npx cap add ios` / `cap sync`; `.gitignore` keeps the generated copies out of
git.

## Changing the tenant

The Android origin is the flavor's `capacitor.config.json`; `SuiteConfig` reads it at runtime, so one codebase serves both flavors. Change:

1. `mobile/capacitor.config.json` → `server.url` (and the flavor copies under `android/app/src/<flavor>/assets/` → `server.url`)
2. `server/frontend/src/utils/deepLink.ts` → `SITE_HOSTS`

## Build

CI (`.github/workflows/mobile.yml`) builds on every change under `mobile/`:

> Actions → **Build mobile APK** → Artifacts → `home-office-mobile-debug`

Locally, with Node 22, JDK 21 and the Android SDK:

```bash
npm install
npx cap sync android
cd android && ./gradlew assembleDebug
```

The APK is `android/app/build/outputs/apk/debug/app-debug.apk`. It is a debug
build: sign it for distribution (see the root README's release section).

## Remaining work

| Item | Why it is not done |
|---|---|
| Push notifications | Needs a Firebase project (`google-services.json`) and a Frappe endpoint that maps FCM tokens to users. The plugin and `POST_NOTIFICATIONS` permission are already in place; nothing fakes a token |
| iOS | `npx cap add ios` is the port; it needs a Mac to sign/build |
| Sheets on a phone | The canvas engine has no touch gestures. `SheetEditor.vue` keeps its "Open on desktop" guard below 720px on purpose |
| Offline editing | Editing needs the server for bytes. Offline today = cached lists + queued uploads |
| App links | `hackabi://` works now; `https://office.hackabi.com/...` universal links need `assetlinks.json` plus `autoVerify` on the intent filters |
| Release signing / store listing | Debug key today; Play needs a release keystore and a policy review of the bundled licences (see `ENGINE-DECISION.md`) |
