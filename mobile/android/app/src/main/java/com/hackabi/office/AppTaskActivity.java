package com.hackabi.office;

import android.app.ActivityManager;
import android.os.Build;
import android.os.Bundle;

import androidx.core.view.WindowCompat;

import com.getcapacitor.BridgeActivity;
import com.getcapacitor.CapConfig;

import org.json.JSONObject;

/**
 * Another app of the workspace as a separate, independent Android task.
 *
 * The launcher ({@link MainActivity}) stays the home for the installed brand.
 * {@code SuiteNativePlugin.openApp} starts a fresh task of this activity pinned
 * to the route the chosen app owns (/sheets, /slides, /mail, ...); Android shows
 * it as its own card in Recents, labelled with the name carried in the intent
 * extra. Each task gets its own WebView, but they share one login session via
 * the shared WebView cookie store, so you minimise, switch between and co-use
 * the apps the same way as any other app on this phone.
 *
 * The route is a path on this site's origin, never an arbitrary URL (the
 * plugin validates it again): every task loads the same host the launcher does.
 */
public class AppTaskActivity extends BridgeActivity {
    public static final String EXTRA_URL = "org.hackabi.suite.EXTRA_URL";
    public static final String EXTRA_TITLE = "org.hackabi.suite.EXTRA_TITLE";
    private static final String DEFAULT_URL = "https://office.hackabi.com/suite";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        String url = getIntent().getStringExtra(EXTRA_URL);
        String title = getIntent().getStringExtra(EXTRA_TITLE);
        this.config = taskConfig(url);
        setTaskLabel(title == null || title.isEmpty() ? "Home Office" : title);
        // The task is a full window, not a shout-through: ask the platform to
        // bound the content to the system bars, so the page doesn't run into
        // the status and gesture/nav bars. Same fix as the launcher.
        WindowCompat.setDecorFitsSystemWindows(getWindow(), true);
        // Same web layer, plugins and session as the launcher.
        registerPlugin(SuiteNativePlugin.class);
        super.onCreate(savedInstanceState);
        WindowCompat.setDecorFitsSystemWindows(getWindow(), true);
        DownloadBridge.install(this);
    }

    /** The shell serves the whole workspace as this one origin. */
    private CapConfig taskConfig(String url) {
        String fromRoute = (url == null || url.isEmpty()) ? null : url;
        String resolved = fromRoute != null ? fromRoute : (SuiteConfig.serverUrl(getAssets()) != null ? SuiteConfig.serverUrl(getAssets()) : DEFAULT_URL);
        String errorPath = "index.html";
        String scheme = "https";
        JSONObject plugins = null;
        try {
            JSONObject raw = new JSONObject(SuiteConfig.readAsset(getAssets(), "capacitor.config.json"));
            JSONObject androidBlock = raw.optJSONObject("android");
            if (androidBlock != null) {
                errorPath = androidBlock.optString("errorPath", "index.html");
                scheme = androidBlock.optString("androidScheme", "https");
            }
            plugins = raw.optJSONObject("plugins");
        } catch (Exception ignored) {
            // A malformed/missing config must not kill task launch; the
            // fallbacks below are the settings capacitor.config.json carries.
        }
        return new CapConfig.Builder(this)
                .setServerUrl(resolved)
                .setAndroidScheme(scheme)
                .setErrorPath(errorPath)
                .setHTML5mode(true)
                .setResolveServiceWorkerRequests(true)
                .setPluginsConfiguration(plugins)
                .create();
    }

    /** Recents shows this title; without it every task reads "Home Office". */
    private void setTaskLabel(String label) {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                setTaskDescription(new ActivityManager.TaskDescription.Builder()
                        .setLabel(label)
                        .setBackgroundColor(0xff001f54)
                        .build());
            } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
                setTaskDescription(new ActivityManager.TaskDescription(label, 0, 0xff001f54));
            }
        } catch (Exception ignored) {
            // A custom task description is cosmetic; never crash the launcher.
        }
    }
}
