package com.hackabi.office;

import android.content.Intent;
import android.os.Bundle;

import androidx.core.view.WindowCompat;

import com.getcapacitor.BridgeActivity;
import com.getcapacitor.PluginHandle;

/**
 * Home Office shell entry point.
 *
 * Capacitor already supplies what the old hand-rolled shell had to write by
 * hand: the file chooser, camera/microphone grants for WebRTC (Meet), safe-area
 * insets and the bridge to native plugins. What it does not supply is a
 * DownloadListener (so private Drive downloads get a real download manager
 * entry with the session cookie); that is installed here, sharing the code
 * with every app task.
 *
 * The custom plugin {@link SuiteNativePlugin} carries the remaining shell
 * capabilities: files that arrive through "Open with"/Share (uploaded to Drive
 * through the same Frappe endpoint the web UI uses) and explicit downloads
 * requested by the page.
 */
public class MainActivity extends BridgeActivity {

    @Override
    public void onCreate(Bundle savedInstanceState) {
        // The app targets SDK 36, where every app draws under the system bars by
        // default (edge-to-edge). The editors don't cover the status bar or the
        // navigation bar — they used to, because nobody opted back out — so we
        // ask the window to bound the content to the bars instead of painting
        // underneath them. The bars are coloured to match the page chrome
        // (`@color/colorWhite`, dark glyphs) rather than the navy splash.
        WindowCompat.setDecorFitsSystemWindows(getWindow(), true);
        // Must be registered before super.onCreate(): BridgeActivity reads it
        // when it builds the bridge.
        registerPlugin(SuiteNativePlugin.class);
        super.onCreate(savedInstanceState);
        // Called again after super.onCreate: the splash library flips the window
        // to `postSplashScreenTheme` during it, and we want the layout that the
        // still-fully-initialized activity is wearing now to be the one we asked
        // to fit the system bars.
        WindowCompat.setDecorFitsSystemWindows(getWindow(), true);
        DownloadBridge.install(this);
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
}
