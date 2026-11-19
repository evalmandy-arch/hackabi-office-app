package com.hackabi.office;

import android.app.DownloadManager;
import android.content.Context;
import android.net.Uri;
import android.os.Environment;
import android.webkit.CookieManager;
import android.webkit.URLUtil;
import android.util.Log;

import com.getcapacitor.BridgeActivity;

/**
 * Rendering taps on &lt;a download&gt; inside any of this package's WebViews. The
 * launcher and every app task share it, so a tray download id, the session
 * cookie and the Downloads destination are identical no matter which app the tap
 * happened in.
 */
final class DownloadBridge {
    private DownloadBridge() {}

    static void install(BridgeActivity activity) {
        if (activity.getBridge() == null || activity.getBridge().getWebView() == null) return;
        activity.getBridge().getWebView().setDownloadListener((url, userAgent, contentDisposition, mimeType, contentLength) -> {
            try {
                if (url == null || url.startsWith("blob:") || url.startsWith("data:")) {
                    toast(activity, "This download has to start from the page.");
                    return;
                }
                DownloadManager.Request req = new DownloadManager.Request(Uri.parse(url));
                String cookie = CookieManager.getInstance().getCookie(SuiteConfig.origin(activity.getAssets()));
                if (cookie != null) req.addRequestHeader("Cookie", cookie);
                if (userAgent != null) req.addRequestHeader("User-Agent", userAgent);
                if (mimeType != null) req.setMimeType(mimeType);
                String name = URLUtil.guessFileName(url, contentDisposition, mimeType);
                req.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name);
                req.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                DownloadManager dm = (DownloadManager) activity.getSystemService(Context.DOWNLOAD_SERVICE);
                if (dm == null) {
                    toast(activity, "This device has no download manager.");
                    return;
                }
                dm.enqueue(req);
                toast(activity, "Downloading " + name);
            } catch (Exception e) {
                Log.w("DownloadBridge", "download failed", e);
                toast(activity, "Download failed.");
            }
        });
    }

    static void toast(BridgeActivity activity, String message) {
        android.widget.Toast.makeText(activity, message, android.widget.Toast.LENGTH_SHORT).show();
    }
}
