package org.hackabi.suite;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.OpenableColumns;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.PermissionRequest;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Thin Android shell around the live Home Office site.
 *
 * It deliberately contains no business logic and no third-party libraries: the
 * site is the app. This layer exists only for the things a PWA cannot do on
 * Android — being a real "Open with" / Share target, real downloads, a back
 * button that returns to the app tray, and granting the WebView camera &
 * microphone access so Meet runs inside the app instead of Chrome.
 *
 * Files opened with or shared to this app are uploaded to Drive through the
 * same whitelisted endpoint the web UI uses, with the WebView's own session
 * cookie and CSRF token, then the app shows Drive.
 */
public class MainActivity extends Activity {

    private static final String HOST = "office.hackabi.com";
    private static final String BASE = "https://" + HOST;
    private static final String HOME = BASE + "/suite";
    private static final String DRIVE = BASE + "/drive";
    private static final String UPLOAD_URL = BASE + "/api/method/suite.drive.api.files.upload_file";

    private static final int REQ_FILE_CHOOSER = 1001;
    private static final int REQ_MEDIA_PERMISSIONS = 1002;

    private WebView webView;
    private ValueCallback<Uri[]> pendingFileChooser;

    /**
     * A getUserMedia() call that is parked while Android shows its own permission
     * dialog. The WebView cannot prompt for camera or microphone by itself.
     */
    private PermissionRequest pendingPermissionRequest;
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final Handler main = new Handler(Looper.getMainLooper());

    private String csrfToken = "";
    private volatile Uri pendingUpload;
    private volatile boolean pageReady;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        webView = new WebView(this);
        webView.setLayoutParams(new android.widget.FrameLayout.LayoutParams(
                android.view.ViewGroup.LayoutParams.MATCH_PARENT,
                android.view.ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(webView);

        WebSettings s = webView.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        // A call must be able to play the other person the moment it connects;
        // the tap on "Join" is the gesture, not every later audio track.
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setSupportMultipleWindows(false);

        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(webView, true);

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                String scheme = uri.getScheme() == null ? "" : uri.getScheme().toLowerCase(Locale.ROOT);
                if (!scheme.equals("http") && !scheme.equals("https")) {
                    openExternally(uri);
                    return true;
                }
                String host = uri.getHost() == null ? "" : uri.getHost();
                if (!HOST.equalsIgnoreCase(host)) {
                    openExternally(uri);
                    return true;
                }
                return false;
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                pageReady = true;
                if (pendingUpload != null) {
                    startUpload();
                }
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(final PermissionRequest request) {
                // Called when the page asks for the camera or microphone (Meet's
                // getUserMedia). Android still owns the actual permission, so
                // grant the page only once the app itself holds it.
                runOnUiThread(() -> {
                    if (hasMediaPermissions()) {
                        request.grant(request.getResources());
                    } else {
                        pendingPermissionRequest = request;
                        requestMediaPermissionsIfNeeded();
                    }
                });
            }

            @Override
            public void onPermissionRequestCanceled(PermissionRequest request) {
                if (pendingPermissionRequest == request) {
                    pendingPermissionRequest = null;
                }
            }

            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                             WebChromeClient.FileChooserParams params) {
                if (pendingFileChooser != null) {
                    pendingFileChooser.onReceiveValue(null);
                }
                pendingFileChooser = callback;
                try {
                    startActivityForResult(params.createIntent(), REQ_FILE_CHOOSER);
                    return true;
                } catch (ActivityNotFoundException e) {
                    pendingFileChooser = null;
                    return false;
                }
            }
        });

        webView.setDownloadListener((url, userAgent, contentDisposition, mimeType, contentLength) -> {
            try {
                DownloadManager.Request req = new DownloadManager.Request(Uri.parse(url));
                String cookie = CookieManager.getInstance().getCookie(BASE);
                if (cookie != null) {
                    req.addRequestHeader("Cookie", cookie);
                }
                if (userAgent != null) {
                    req.addRequestHeader("User-Agent", userAgent);
                }
                if (mimeType != null) {
                    req.setMimeType(mimeType);
                }
                String name = URLUtil.guessFileName(url, contentDisposition, mimeType);
                req.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name);
                req.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                DownloadManager dm = (DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE);
                if (dm != null) {
                    dm.enqueue(req);
                    toast("Downloading " + name);
                    return;
                }
                openExternally(Uri.parse(url));
            } catch (Exception e) {
                openExternally(Uri.parse(url));
            }
        });

        webView.loadUrl(HOME);
        handleIntent(getIntent());
        requestMediaPermissionsIfNeeded();
    }

    /** Both permissions are needed together: a meeting wants video and sound. */
    private boolean hasMediaPermissions() {
        return checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED
                && checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
    }

    private void requestMediaPermissionsIfNeeded() {
        if (hasMediaPermissions()) {
            return;
        }
        requestPermissions(new String[]{Manifest.permission.CAMERA, Manifest.permission.RECORD_AUDIO},
                REQ_MEDIA_PERMISSIONS);
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        if (requestCode == REQ_MEDIA_PERMISSIONS) {
            PermissionRequest pending = pendingPermissionRequest;
            pendingPermissionRequest = null;
            if (pending != null) {
                if (hasMediaPermissions()) {
                    pending.grant(pending.getResources());
                } else {
                    pending.deny();
                    toast("Camera and microphone access is needed for meetings");
                    openAppSettingsIfBlocked();
                }
            }
            return;
        }
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
    }

    /**
     * Android stops showing the permission dialog once someone has chosen "don't
     * ask again". The only way forward is the app's own settings screen.
     */
    private void openAppSettingsIfBlocked() {
        boolean canAsk = shouldShowRequestPermissionRationale(Manifest.permission.CAMERA)
                || shouldShowRequestPermissionRationale(Manifest.permission.RECORD_AUDIO);
        if (canAsk) {
            return;
        }
        try {
            Intent settings = new Intent(
                    android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    Uri.parse("package:" + getPackageName()));
            settings.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(settings);
            toast("Turn on Camera and Microphone for this app");
        } catch (Exception ignored) {
            // nothing sensible to do if settings cannot be opened
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleIntent(intent);
    }

    /** A file arrived from "Open with" or the Share sheet. */
    private void handleIntent(Intent intent) {
        if (intent == null) {
            return;
        }
        Uri uri = null;
        String action = intent.getAction();
        if (Intent.ACTION_VIEW.equals(action)) {
            uri = intent.getData();
        } else if (Intent.ACTION_SEND.equals(action)) {
            uri = intent.getParcelableExtra(Intent.EXTRA_STREAM);
        }
        if (uri == null) {
            return;
        }
        pendingUpload = uri;
        if (pageReady && webView.getUrl() != null) {
            startUpload();
        } else {
            // The page may never finish (offline, slow); do not lose the file.
            main.postDelayed(() -> {
                if (pendingUpload != null) {
                    startUpload();
                }
            }, 12000);
        }
    }

    private void startUpload() {
        final Uri uri = pendingUpload;
        if (uri == null) {
            return;
        }
        pendingUpload = null;

        webView.evaluateJavascript("window.csrf_token || ''", value -> {
            if (value != null) {
                String t = value.trim();
                if (t.startsWith("\"") && t.endsWith("\"") && t.length() > 1) {
                    t = t.substring(1, t.length() - 1);
                }
                if (!t.isEmpty() && !"null".equals(t)) {
                    csrfToken = t;
                }
            }
            uploadToDrive(uri);
        });
    }

    private void uploadToDrive(Uri uri) {
        final String name = displayName(uri);
        toast("Sending " + name + " to Drive…");

        io.execute(() -> {
            HttpURLConnection conn = null;
            try {
                String boundary = "----hackabi" + System.currentTimeMillis();
                conn = (HttpURLConnection) new URL(UPLOAD_URL).openConnection();
                conn.setRequestMethod("POST");
                conn.setDoOutput(true);
                conn.setConnectTimeout(30000);
                conn.setReadTimeout(180000);
                conn.setRequestProperty("Content-Type", "multipart/form-data; boundary=" + boundary);
                conn.setRequestProperty("Accept", "application/json");

                String cookie = CookieManager.getInstance().getCookie(BASE);
                if (cookie != null) {
                    conn.setRequestProperty("Cookie", cookie);
                }
                if (!csrfToken.isEmpty()) {
                    conn.setRequestProperty("X-Frappe-CSRF-Token", csrfToken);
                }

                OutputStream out = conn.getOutputStream();
                String safeName = name.replace("\"", "'");
                out.write(("--" + boundary + "\r\n").getBytes("UTF-8"));
                out.write(("Content-Disposition: form-data; name=\"file\"; filename=\""
                        + safeName + "\"\r\n").getBytes("UTF-8"));
                out.write("Content-Type: application/octet-stream\r\n\r\n".getBytes("UTF-8"));

                try (InputStream in = getContentResolver().openInputStream(uri)) {
                    if (in == null) {
                        throw new IllegalStateException("cannot read the selected file");
                    }
                    byte[] buf = new byte[64 * 1024];
                    int n;
                    while ((n = in.read(buf)) > 0) {
                        out.write(buf, 0, n);
                    }
                }
                out.write("\r\n".getBytes("UTF-8"));
                out.write(("--" + boundary + "--\r\n").getBytes("UTF-8"));
                out.flush();
                out.close();

                final int code = conn.getResponseCode();
                if (code >= 200 && code < 300) {
                    main.post(() -> {
                        toast("Saved to Drive");
                        webView.loadUrl(DRIVE);
                    });
                } else {
                    main.post(() -> toast("Upload failed (" + code + ")"));
                }
            } catch (Exception e) {
                main.post(() -> toast("Upload failed: " + e.getClass().getSimpleName()));
            } finally {
                if (conn != null) {
                    conn.disconnect();
                }
            }
        });
    }

    private String displayName(Uri uri) {
        String name = null;
        try (Cursor c = getContentResolver().query(uri, null, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                int idx = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (idx >= 0) {
                    name = c.getString(idx);
                }
            }
        } catch (Exception ignored) {
            // fall through to the path segment
        }
        if (name == null || name.isEmpty()) {
            name = uri.getLastPathSegment();
        }
        if (name == null || name.isEmpty()) {
            name = "upload";
        }
        int slash = name.lastIndexOf('/');
        if (slash >= 0) {
            name = name.substring(slash + 1);
        }
        return name;
    }

    private void openExternally(Uri uri) {
        try {
            Intent i = new Intent(Intent.ACTION_VIEW, uri);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        } catch (ActivityNotFoundException ignored) {
            // nothing can handle it; staying put is the right behaviour
        }
    }

    private void toast(String msg) {
        Toast.makeText(this, msg, Toast.LENGTH_SHORT).show();
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == REQ_FILE_CHOOSER) {
            Uri[] results = null;
            if (resultCode == Activity.RESULT_OK && data != null) {
                if (data.getClipData() != null) {
                    int count = data.getClipData().getItemCount();
                    results = new Uri[count];
                    for (int i = 0; i < count; i++) {
                        results[i] = data.getClipData().getItemAt(i).getUri();
                    }
                } else if (data.getData() != null) {
                    results = new Uri[]{data.getData()};
                }
            }
            if (pendingFileChooser != null) {
                pendingFileChooser.onReceiveValue(results);
                pendingFileChooser = null;
            }
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            // Never kill the app from the tray: send it to the background so the
            // session and the current page survive.
            moveTaskToBack(true);
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();
    }

    @Override
    protected void onDestroy() {
        if (webView != null) {
            webView.loadUrl("about:blank");
            webView.destroy();
            webView = null;
        }
        io.shutdownNow();
        super.onDestroy();
    }
}
