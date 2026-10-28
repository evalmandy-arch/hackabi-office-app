# Hackabi Suite — Android shell

A thin, dependency-free Android WebView app around **https://hackabidesk.duckdns.org/suite**.

The site *is* the app. This container exists only for the things a PWA cannot do on
Android:

| Feature | How |
|---|---|
| Appears in **Open with** for .docx / .xlsx / .pptx / .pdf / images | `ACTION_VIEW` intent filters in `AndroidManifest.xml` |
| Appears in the **Share sheet** | `ACTION_SEND` intent filter |
| Files opened or shared in are **uploaded to Drive** | `suite.drive.api.files.upload_file`, using the WebView session cookie + CSRF token |
| **Back** returns to the tray, never exits | `onBackPressed` → `goBack()` → `moveTaskToBack()` |
| Real **downloads** (PDFs, attachments) | `DownloadManager`, with the session cookie attached |
| Session survives restarts | WebView cookie store + `CookieManager.flush()` |
| **Meet opens in Chrome** | `/meet` paths handed to `ACTION_VIEW` — WebRTC is fragile in WebView |

No Capacitor, no Cordova, no AndroidX, no third-party libraries: the APK is a few
hundred KB and cold-starts in the time it takes to reach the network.

## Build

CI builds on every push to `main` and on manual dispatch:

> Actions → **Build APK** → latest run → Artifacts → `hackabi-suite-debug`

Download the zip, unzip, and install `app-debug.apk` on the phone
(allow "install unknown apps" for your file manager or browser when prompted).

The debug APK is signed with a throwaway debug key. That is fine for sideloading.
If this ever goes to the Play Store, add a real keystore as CI secrets — see below.

## Local build (optional)

Needs JDK 17 + the Android SDK. `local.properties` must point at your SDK:

```
sdk.dir=C:\\Users\\<you>\\AppData\\Local\\Android\\Sdk
```

Then:

```
gradle :app:assembleDebug
```

## Changing the server

Everything is in `MainActivity.java`:

```java
private static final String HOST = "hackabidesk.duckdns.org";
```

## Release signing (later)

1. `keytool -genkey -v -keystore release.jks -alias hackabi -keyalg RSA -keysize 2048 -validity 10000`
2. Add repo secrets: `KEYSTORE_BASE64` (`base64 -w0 release.jks`), `KEYSTORE_PASSWORD`, `KEY_ALIAS`, `KEY_PASSWORD`
3. Add a `signingConfigs` block to `app/build.gradle` and a release job to the workflow.
4. **Back the keystore up.** Lose it and the installed app can never be updated — only uninstalled.
