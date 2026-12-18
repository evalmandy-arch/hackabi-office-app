package com.hackabi.office;

import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Environment;
import android.provider.OpenableColumns;
import android.webkit.CookieManager;
import android.webkit.URLUtil;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Native capabilities the Suite web layer cannot reach on its own.
 *
 * The shell carries no business logic: it hands files that arrived through
 * "Open with" / the Share sheet to the very endpoint the web UI uses
 * (`suite.drive.api.files.upload_file`) with the WebView's own session cookie
 * and CSRF token, and it enqueues real downloads in Android's DownloadManager
 * (attaching the session cookie so private files download).
 *
 * Registered from MainActivity with `registerPlugin(SuiteNativePlugin.class)`;
 * wired to the SPA in server/frontend/src/utils/native.ts.
 */
@CapacitorPlugin(name = "SuiteNative")
public class SuiteNativePlugin extends Plugin {

    private static final String FALLBACK_BASE = "https://desk.hackabi.com";
    /** Suite hosts allowed to open as their own in-app task. */
    private static final String BOOKING_HOST = "book.hackabi.com";
    private String resolvedOrigin;

    /** The origin this package is configured to serve (per flavor, via capacitor.config.json). */
    private String origin() {
        if (resolvedOrigin == null) {
            resolvedOrigin = SuiteConfig.origin(getContext().getAssets());
            if (resolvedOrigin == null || resolvedOrigin.isEmpty()) resolvedOrigin = FALLBACK_BASE;
        }
        return resolvedOrigin;
    }

    /** Files that arrived with "Open with" or the Share sheet, if any. */
    @PluginMethod
    public void pendingShare(PluginCall call) {
        JSObject ret = new JSObject();
        try {
            ret.put("items", itemsArray(getActivity().getIntent()));
        } catch (Exception e) {
            call.reject("cannot read the incoming share: " + e.getMessage());
            return;
        }
        call.resolve(ret);
    }

    /**
     * Upload every file that arrived with the intent, then clear the intent so a
     * reload does not upload it twice. Resolves with the created Drive files,
     * never throws: a bad file is reported in `failed`, not as a rejection.
     */
    @PluginMethod
    public void uploadPending(PluginCall call) {
        final String csrf = call.getString("csrfToken", "");
        final List<Uri> uris = sharedUris(getActivity().getIntent());
        clearShare(getActivity().getIntent());

        if (uris.isEmpty()) {
            JSObject ret = new JSObject();
            ret.put("uploaded", 0);
            ret.put("failed", 0);
            call.resolve(ret);
            return;
        }

        getBridge().execute(() -> {
            List<JSObject> files = new ArrayList<>();
            int failed = 0;
            String lastError = null;
            for (Uri uri : uris) {
                JSObject result = upload(uri, csrf);
                if (result.has("error")) {
                    failed++;
                    lastError = result.optString("error");
                } else {
                    files.add(result);
                }
            }
            JSObject ret = new JSObject();
            ret.put("uploaded", files.size());
            ret.put("failed", failed);
            ret.put("files", new JSArray(files));
            if (lastError != null) ret.put("error", lastError);
            final JSObject resolved = ret;
            getActivity().runOnUiThread(() -> call.resolve(resolved));
        });
    }

    /** Enqueue a download in Android's DownloadManager, with the session cookie. */
    @PluginMethod
    public void download(PluginCall call) {
        String url = call.getString("url");
        if (url == null || url.isEmpty()) {
            call.reject("url is required");
            return;
        }
        String name = call.getString("fileName", URLUtil.guessFileName(url, null, null));
        try {
            android.app.DownloadManager.Request req =
                    new android.app.DownloadManager.Request(Uri.parse(url));
            String cookie = CookieManager.getInstance().getCookie(origin());
            if (cookie != null) req.addRequestHeader("Cookie", cookie);
            req.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name);
            req.setNotificationVisibility(
                    android.app.DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            android.app.DownloadManager dm =
                    (android.app.DownloadManager) getContext().getSystemService(android.content.Context.DOWNLOAD_SERVICE);
            if (dm == null) {
                call.reject("no download manager on this device");
                return;
            }
            long id = dm.enqueue(req);
            JSObject ret = new JSObject();
            ret.put("id", id);
            ret.put("fileName", name);
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("download failed: " + e.getMessage());
        }
    }

    /**
     * Called by MainActivity.onNewIntent(): a share that arrived while the app
     * was already open. Cold starts are covered by {@link #pendingShare}.
     */
    public void onShareIntent(Intent intent) {
        if (sharedUris(intent).isEmpty()) return;
        JSObject data = new JSObject();
        try {
            data.put("items", itemsArray(intent));
        } catch (Exception e) {
            return;
        }
        notifyListeners("shareReceived", data);
    }

    /**
     * Launch another app of this workspace as its own Android task.
     *
     * openApp({ route: "/sheets", name: "sheets", title: "Sheets" })
     *   starts a fresh task of {@link AppTaskActivity} pinned to that path on
     *   this site's origin, labelled "Sheets" in Recents. One WebView each,
     *   one shared login session; the shell schedules a genuinely separate
     *   app-shaped destination — the user minimises, switches between and
     *   co-uses them concurrently.
     *
     * Validation mirrors the web rule: the destination is either a path on
     * this site's origin or an absolute URL on one of the Suite's own hosts
     * (desk or book), over https, with no credentials or custom port.
     */
    @PluginMethod
    public void openApp(PluginCall call) {
        String route = call.getString("route");
        String title = call.getString("title", "Home Office");
        if (route == null || route.isEmpty() || route.length() > 4096) {
            call.reject("route must be a Suite destination");
            return;
        }
        String target;
        Uri parsed = Uri.parse(route);
        String scheme = parsed.getScheme();
        String host = parsed.getHost();
        String ownHost = Uri.parse(origin()).getHost();
        if ("https".equalsIgnoreCase(scheme) && host != null) {
            String lower = host.toLowerCase(Locale.ROOT);
            if (!lower.equals(ownHost == null ? "" : ownHost.toLowerCase(Locale.ROOT))
                    && !lower.equals(BOOKING_HOST)) {
                call.reject("host is not part of this Suite");
                return;
            }
            if (parsed.getUserInfo() != null || parsed.getPort() >= 0) {
                call.reject("unexpected URL credentials or port");
                return;
            }
            target = parsed.toString();
        } else if (route.startsWith("/") && route.indexOf(':') < 0) {
            target = origin() + route;
        } else {
            call.reject("route must be a Suite destination");
            return;
        }
        Intent intent = new Intent(getContext(), AppTaskActivity.class);
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_MULTIPLE_TASK);
        intent.putExtra(AppTaskActivity.EXTRA_URL, target);
        intent.putExtra(AppTaskActivity.EXTRA_TITLE,
                title == null || title.isEmpty() ? "Home Office" : title);
        getContext().startActivity(intent);
        call.resolve();
    }

    // ------------------------------------------------------------------ //

    private JSArray itemsArray(Intent intent) {
        List<JSObject> items = new ArrayList<>();
        for (Uri uri : sharedUris(intent)) {
            JSObject item = new JSObject();
            item.put("name", displayName(uri));
            item.put("uri", uri.toString());
            items.add(item);
        }
        return new JSArray(items);
    }

    /** @return the file URIs carried by ACTION_VIEW / ACTION_SEND / ACTION_SEND_MULTIPLE. */
    private List<Uri> sharedUris(Intent intent) {
        List<Uri> out = new ArrayList<>();
        if (intent == null) return out;
        String action = intent.getAction();
        if (Intent.ACTION_VIEW.equals(action)) {
            Uri data = intent.getData();
            if (data != null && isFileUri(data)) out.add(data);
        } else if (Intent.ACTION_SEND.equals(action)) {
            Uri extra = intent.getParcelableExtra(Intent.EXTRA_STREAM);
            if (extra != null) out.add(extra);
        } else if (Intent.ACTION_SEND_MULTIPLE.equals(action)) {
            ArrayList<Uri> extras = intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
            if (extras != null) out.addAll(extras);
        }
        return out;
    }

    /** content:// and file:// are files; http(s) and hackabi:// belong to the deep-link handler. */
    private boolean isFileUri(Uri uri) {
        String scheme = uri.getScheme() == null ? "" : uri.getScheme().toLowerCase(Locale.ROOT);
        return scheme.equals("content") || scheme.equals("file");
    }

    /** Clear only a consumed file share, so App's appUrlOpen still sees deep links. */
    private void clearShare(Intent intent) {
        if (intent == null) return;
        String action = intent.getAction();
        if (Intent.ACTION_VIEW.equals(action) && intent.getData() != null && isFileUri(intent.getData())) {
            intent.setData(null);
        }
        intent.removeExtra(Intent.EXTRA_STREAM);
        intent.setClipData(null);
    }

    /**
     * Multipart POST to Drive's upload endpoint, the same one the web UI calls.
     * @return { name, fileName } on success, or { error } on failure.
     */
    private JSObject upload(Uri uri, String csrf) {
        HttpURLConnection conn = null;
        try {
            String name = displayName(uri);
            String boundary = "----hackabi" + System.currentTimeMillis();
            conn = (HttpURLConnection) new URL(origin() + "/api/method/suite.drive.api.files.upload_file").openConnection();
            conn.setRequestMethod("POST");
            conn.setDoOutput(true);
            conn.setConnectTimeout(30000);
            conn.setReadTimeout(180000);
            conn.setRequestProperty("Content-Type", "multipart/form-data; boundary=" + boundary);
            conn.setRequestProperty("Accept", "application/json");

            String cookie = CookieManager.getInstance().getCookie(origin());
            if (cookie != null) conn.setRequestProperty("Cookie", cookie);
            if (csrf != null && !csrf.isEmpty()) conn.setRequestProperty("X-Frappe-CSRF-Token", csrf);

            OutputStream out = conn.getOutputStream();
            String safeName = name.replace("\"", "'");
            out.write(("--" + boundary + "\r\n").getBytes("UTF-8"));
            out.write(("Content-Disposition: form-data; name=\"file\"; filename=\""
                    + safeName + "\"\r\n").getBytes("UTF-8"));
            out.write("Content-Type: application/octet-stream\r\n\r\n".getBytes("UTF-8"));

            try (InputStream in = getContext().getContentResolver().openInputStream(uri)) {
                if (in == null) return error("cannot read " + name);
                byte[] buf = new byte[64 * 1024];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            }
            out.write("\r\n".getBytes("UTF-8"));
            out.write(("--" + boundary + "--\r\n").getBytes("UTF-8"));
            out.flush();
            out.close();

            int code = conn.getResponseCode();
            if (code < 200 || code >= 300) return error("HTTP " + code);

            JSObject file = parseUploaded(readBody(conn));
            if (file == null) return error("unexpected response from Drive");
            file.put("fileName", name);
            return file;
        } catch (Exception e) {
            return error(e.getClass().getSimpleName());
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    /** Frappe wraps a whitelisted method's return value in {"message": …}. */
    private JSObject parseUploaded(String body) {
        if (body == null || body.isEmpty()) return null;
        try {
            JSONObject root = new JSONObject(body);
            JSONObject message = root.optJSONObject("message");
            if (message == null) return null;
            String name = message.optString("name", null);
            if (name == null || name.isEmpty()) return null;
            JSObject file = new JSObject();
            file.put("name", name);
            return file;
        } catch (Exception e) {
            return null;
        }
    }

    private String readBody(HttpURLConnection conn) throws Exception {
        InputStream in = conn.getInputStream();
        StringBuilder sb = new StringBuilder();
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(in, "UTF-8"))) {
            String line;
            while ((line = reader.readLine()) != null) sb.append(line);
        }
        return sb.toString();
    }

    private JSObject error(String message) {
        JSObject ret = new JSObject();
        ret.put("error", message);
        return ret;
    }

    private String displayName(Uri uri) {
        String name = null;
        try (Cursor c = getContext().getContentResolver().query(uri, null, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                int idx = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (idx >= 0) name = c.getString(idx);
            }
        } catch (Exception ignored) {
            // fall through to the path segment
        }
        if (name == null || name.isEmpty()) name = uri.getLastPathSegment();
        if (name == null || name.isEmpty()) name = "upload";
        int slash = name.lastIndexOf('/');
        return slash >= 0 ? name.substring(slash + 1) : name;
    }
}
