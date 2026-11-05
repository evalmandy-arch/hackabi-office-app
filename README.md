# Home Office

The phone app and the server sources for **Home Office — Your Digital Workspace.**

| Folder | What it is |
|---|---|
| `app/` | The Android app: a thin WebView shell around **https://desk.hackabi.com/suite** |
| `server/` | Everything customised on the server: branded SPA source, Suite Python package, image recipe |

## The phone app

A thin, dependency-free Android WebView app. The site *is* the app; the shell
exists only for the things a PWA cannot do on Android:

| Feature | How |
|---|---|
| Appears in **Open with** for .docx / .xlsx / .pptx / .pdf / images | `ACTION_VIEW` intent filters in `AndroidManifest.xml` |
| Appears in the **Share sheet** | `ACTION_SEND` intent filter |
| Files opened or shared in are **uploaded to Drive** | `suite.drive.api.files.upload_file`, using the WebView session cookie + CSRF token |
| **Back** returns to the tray, never exits | `onBackPressed` → `goBack()` → `moveTaskToBack()` |
| Real **downloads** (PDFs, attachments) | `DownloadManager`, with the session cookie attached |
| Session survives restarts | WebView cookie store + `CookieManager.flush()` |
| **Meet stays inside the app** | Camera + microphone are granted to the WebView so Meet can run there |

No Capacitor, no Cordova, no AndroidX, no third-party libraries: the APK is a few
hundred KB and cold-starts in the time it takes to reach the network.

The launcher icon, round icon and splash screen are generated from
`server/frontend/src/assets/brand/home-office-icon.svg` on a Deep Navy
(`#001F54`) background.

### Build

CI builds on every push to `main` and on manual dispatch:

> Actions → **Build APK** → latest run → Artifacts → `hackabi-suite-debug`

Download the zip, unzip, and install `app-debug.apk` on the phone
(allow "install unknown apps" for your file manager or browser when prompted).

The APK is signed with the sideload key committed at `app/keystore/hackabi.jks`,
so a new build installs over the previous one. Keep that file.

### Local build (optional)

Needs JDK 17 + the Android SDK. `local.properties` must point at your SDK:

```
sdk.dir=C:\\Users\\<you>\\AppData\\Local\\Android\\Sdk
```

Then:

```
gradle :app:assembleDebug
```

### Changing the server

Everything is in `MainActivity.java`:

```java
private static final String HOST = "desk.hackabi.com";
```

## The server

See [`server/README.md`](server/README.md) for the image, the SPA build and the
deploy steps. Short version: push to `main`, CI publishes
`ghcr.io/evalmandy-arch/hackabi-suite-backend:latest`, then on `mandy1`:

```bash
cd /root
docker compose -f frappe-compose.yml pull backend frontend
docker compose -f frappe-compose.yml up -d backend frontend
```

Two sites share one bench: **desk.hackabi.com** runs Home Office only, and
**erp.hackabi.com** runs ERPNext + Helpdesk.

## Release signing (later)

1. `keytool -genkey -v -keystore release.jks -alias hackabi -keyalg RSA -keysize 2048 -validity 10000`
2. Add repo secrets: `KEYSTORE_BASE64` (`base64 -w0 release.jks`), `KEYSTORE_PASSWORD`, `KEY_ALIAS`, `KEY_PASSWORD`
3. Add a `signingConfigs` block to `app/build.gradle` and a release job to the workflow.
4. **Back the keystore up.** Lose it and the installed app can never be updated — only uninstalled.
