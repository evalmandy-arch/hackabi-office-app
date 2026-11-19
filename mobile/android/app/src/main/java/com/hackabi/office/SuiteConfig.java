package com.hackabi.office;

import android.content.res.AssetManager;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;

/**
 * What the packaged shell is pointing at.
 *
 * Both flavors of this package (office → office.hackabi.com, desk →
 * desk.hackabi.com) ship the same code but a different
 * `src/<flavor>/assets/capacitor.config.json`; any hardcoded origin here would
 * send one package's traffic to the other site. Reading the packaged config is
 * the one reliable answer, and the fallback is the office site, which is the
 * installed one.
 */
final class SuiteConfig {
    private static final String FALLBACK_ORIGIN = "https://office.hackabi.com";

    private SuiteConfig() {}

    /** `{origin}` — scheme, host and port only (no path), from capacitor.config.json's server.url. */
    static String origin(AssetManager assets) {
        String url = serverUrl(assets);
        if (url == null) return FALLBACK_ORIGIN;
        try {
            java.net.URI uri = new java.net.URI(url);
            String scheme = uri.getScheme() == null ? "https" : uri.getScheme();
            String host = uri.getHost() == null ? "office.hackabi.com" : uri.getHost();
            int port = uri.getPort();
            return scheme + "://" + host + (port > 0 ? ":" + port : "");
        } catch (Exception e) {
            return FALLBACK_ORIGIN;
        }
    }

    /** The packaged server URL verbatim (used for the task's own start page). */
    static String serverUrl(AssetManager assets) {
        try {
            JSONObject raw = new JSONObject(readAsset(assets, "capacitor.config.json"));
            JSONObject server = raw.optJSONObject("server");
            if (server == null) return null;
            String url = server.optString("url", "").trim();
            return url.isEmpty() ? null : url;
        } catch (Exception e) {
            return null;
        }
    }

    static String readAsset(AssetManager assets, String name) throws IOException {
        StringBuilder out = new StringBuilder();
        try (InputStream in = assets.open(name)) {
            ByteArrayOutputStream buffer = new ByteArrayOutputStream();
            byte[] chunk = new byte[4096];
            int n;
            while ((n = in.read(chunk)) != -1) buffer.write(chunk, 0, n);
            out.append(buffer.toString("UTF-8"));
        }
        return out.toString();
    }
}
