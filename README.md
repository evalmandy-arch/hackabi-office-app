# Home Office

The phone app and the server sources for **Home Office — Your Digital Workspace.**

| Folder | What it is |
|---|---|
| `mobile/` | **The Android/iOS app**: a Capacitor 8 shell around **https://office.hackabi.com/suite** |
| `app/` | The previous hand-written WebView shell. Deprecated; kept until the Capacitor build is published |
| `server/` | Everything customised on the server: branded SPA source, Suite Python package, image recipe |

## The phone app (`mobile/`)

One binary, and the site *is* the app. The shell exists only for what a PWA
cannot do on Android; it never renders a second workspace and never owns a
second file store.

| Feature | How |
|---|---|
| Appears in **Open with** for .docx / .xlsx / .pptx / .odt / .ods / .odp / .pdf / images | `ACTION_VIEW` intent filters in `mobile/android/.../AndroidManifest.xml` |
| Appears in the **Share sheet** | `ACTION_SEND` / `ACTION_SEND_MULTIPLE` |
| Files opened or shared in are **uploaded to Drive**, then opened | `SuiteNativePlugin.uploadPending` → `suite.drive.api.files.upload_file` with the WebView session cookie + CSRF token; `src/utils/native.ts` routes to the file |
| Deep links (`hackabi://…`) | `src/utils/deepLink.ts` maps them onto Suite routes; `App.appUrlOpen` + `App.getLaunchUrl` |
| **Back** never exits: it steps back through the SPA, then goes to the tray | `App.backButton` → `router.back()` → `App.minimizeApp()` |
| Real **downloads** (PDFs, attachments) | `DownloadManager`, with the session cookie attached |
| **Meet stays inside the app** | Capacitor grants camera/microphone to the WebView for `getUserMedia`; the file chooser and safe-area insets come from Capacitor too |
| Offline | The Suite service worker (`server/frontend`) caches the app shell and opened files. The shell adds nothing here |

The web layer is **not** bundled: `capacitor.config.json` points at the tenant,
so the app runs the same build as the browser. That is deliberate — the Office
engines are origin-bound (OpenDoc's host-I/O contract, Drive's cookies and
CSRF), so a bundled copy would be a second product with a second file store.
See `server/unified_office/docs/CURRENT-ENGINES-MOBILE.md` for the engine
evaluation and `MOBILE-DESKTOP-WEB.md` for the architecture.

### Build

CI builds the APK on every push to `main` and on manual dispatch:

> Actions → **Build mobile APK** → latest run → Artifacts → `home-office-mobile-debug`

Download the zip, unzip, and install `app-debug.apk` on the phone (allow
"install unknown apps" for your file manager or browser when prompted).

### Local build (optional)

Needs Node 22, JDK 17 and the Android SDK. `mobile/android/local.properties`
must point at your SDK:

```
sdk.dir=C:\\Users\\<you>\\AppData\\Local\\Android\\Sdk
```

Then:

```
cd mobile
npm install
npx cap sync android
cd android && ./gradlew assembleDebug
```

### Changing the tenant

One value, three places — because the origin is baked into the native bridge:

1. `mobile/capacitor.config.json` → `server.url`
2. `mobile/android/.../SuiteNativePlugin.java` → `BASE`
3. `mobile/android/.../AndroidManifest.xml` → the `content`/`file` intent filters

`src/utils/deepLink.ts` also lists the tenant host; it is a plain allow-list.

### What is not wired yet

- **Push notifications.** The Capacitor plugin and the `POST_NOTIFICATIONS`
  permission are in place, but FCM needs a Firebase project
  (`google-services.json`) and a Frappe endpoint that maps device tokens to
  users. Nothing fakes a token in the meantime.
- **iOS.** `mobile/` is Capacitor, so `npx cap add ios` is the whole port, but
  it needs a Mac to sign and build.
- **Sheets on a phone.** The in-house canvas engine has no touch gestures;
  `SheetEditor.vue` keeps its "Open on desktop" guard below 720px on purpose.
- **Offline document editing.** Editing needs the server (OpenDoc's bytes come
  from Drive on demand); offline today means cached lists and queued uploads.

## The legacy shell (`app/`)

A dependency-free Android WebView app that pointed at `desk.hackabi.com`. It is
superseded by `mobile/` and its hostname has been corrected to
`office.hackabi.com` so it still works if an older build is in someone's hands.
Do not add features here.

## The server

See [`server/README.md`](server/README.md) for the image, the SPA build and the
deploy steps. Short version: push to `main`, CI publishes
`ghcr.io/evalmandy-arch/hackabi-office-backend:latest`, then on `mandy1`:

```bash
cd /home/ubuntu
docker compose -f office-compose.yml pull backend frontend
docker compose -f office-compose.yml up -d backend frontend
```

Two sites, two benches: **office.hackabi.com** runs Home Office (this repo) and
**desk.hackabi.com** runs the Suite desk image from `hackabi-suite-app`. The two
images are separate so desk behaviour never changes when office ships.

## Release signing (later)

1. `keytool -genkey -v -keystore release.jks -alias hackabi -keyalg RSA -keysize 2048 -validity 10000`
2. Add repo secrets: `KEYSTORE_BASE64` (`base64 -w0 release.jks`), `KEYSTORE_PASSWORD`, `KEY_ALIAS`, `KEY_PASSWORD`
3. Add a `signingConfigs` block to `mobile/android/app/build.gradle` and a release job to the workflow.
4. **Back the keystore up.** Lose it and the installed app can never be updated — only uninstalled.
