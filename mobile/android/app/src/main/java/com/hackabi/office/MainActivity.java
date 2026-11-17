package com.hackabi.office;

import android.app.DownloadManager;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.webkit.CookieManager;
import android.webkit.URLUtil;
import android.webkit.WebView;
import android.widget.Toast;

import com.getcapacitor.BridgeActivity;
import com.getcapacitor.PluginHandle;

/**
 * Home Office shell entry point.
 *
 * Capacitor already supplies what the old hand-rolled shell had to write by
 * hand: the file chooser, camera/microphone grants for WebRTC (Meet), safe-area
 * insets and the bridge to native plugins. What it does not supply is a
 * DownloadListener (so private Drive downloads get a real download manager
 * entry with the session cookie) — that is installed here.
 *
 * The custom plugin {@link SuiteNativePlugin} carries the two remaining shell
 * capabilities: files that arrive through "Open with"/Share (uploaded to Drive
 * through the same Frappe endpoint the web UI uses) and explicit downloads
 * requested by the page.
 */
public class MainActivity extends BridgeActivity {

    private static final String BASE = "https://office.hackabi.com";

    @Override
    public void onCreate(Bundle savedInstanceState) {
        // Must be registered before super.onCreate(): BridgeActivity reads it
        // when it builds the bridge.
        registerPlugin(SuiteNativePlugin.class);
        super.onCreate(savedInstanceState);
        installDownloadListener();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        // Keep Capacitor's deep-link handling, and make the new intent the
        // activity's current one so SuiteNativePlugin can see a share that
        // arrived while the app was open.
        super.onNewIntent(intent);
        setIntent(intent);

        // Tell the web layer about a share that arrived while running; the
        // cold-start case is read from getIntent() by pendingShare().
        try {
            PluginHandle handle = getBridge() == null ? null : getBridge().getPlugin("SuiteNative");
            if (handle != null && handle.getInstance() instanceof SuiteNativePlugin) {
                ((SuiteNativePlugin) handle.getInstance()).onShareIntent(intent);
            }
        } catch (Exception ignored) {
            // A share is a nice-to-have; never crash the shell over it.
        }
    }

    /**
     * A download tap inside the WebView has no native handler by default: the
     * WebView just does nothing. Route it to DownloadManager with the session
     * cookie, the same way the previous shell did.
     */
    private void installDownloadListener() {
        WebView webView = getBridge() == null ? null : getBridge().getWebView();
        if (webView == null) return;

        webView.setDownloadListener((url, userAgent, contentDisposition, mimeType, contentLength) -> {
            try {
                // DownloadManager cannot fetch blob:/data: URLs; those exist only
                // inside the page, so the page must hand them to native code.
                if (url == null || url.startsWith("blob:") || url.startsWith("data:")) {
                    toast("This download has to start from the page.");
                    return;
                }
                DownloadManager.Request req = new DownloadManager.Request(Uri.parse(url));
                String cookie = CookieManager.getInstance().getCookie(BASE);
                if (cookie != null) req.addRequestHeader("Cookie", cookie);
                if (userAgent != null) req.addRequestHeader("User-Agent", userAgent);
                if (mimeType != null) req.setMimeType(mimeType);
                String name = URLUtil.guessFileName(url, contentDisposition, mimeType);
                req.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name);
                req.setNotificationVisibility(
                        DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                DownloadManager dm = (DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE);
                if (dm == null) {
                    toast("This device has no download manager.");
                    return;
                }
                dm.enqueue(req);
                toast("Downloading " + name);
            } catch (Exception e) {
                toast("Download failed.");
            }
        });
    }

    private void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
    }
}
