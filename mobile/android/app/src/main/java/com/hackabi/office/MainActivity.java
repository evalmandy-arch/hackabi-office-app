package com.hackabi.office;

import android.content.Intent;
import android.os.Bundle;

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
 *
 * The window draws behind the system bars (Android 15+ default, no opt-out on
 * Android 16), so the edge-to-edge fit — and the back gesture: step through the
 * WebView, then leave to the dashboard — are installed in {@link SuiteChrome}.
 */
public class MainActivity extends BridgeActivity {

    @Override
    public void onCreate(Bundle savedInstanceState) {
        // Must be registered before super.onCreate(): BridgeActivity reads it
        // when it builds the bridge.
        registerPlugin(SuiteNativePlugin.class);
        registerPlugin(MeetNativePlugin.class);
        super.onCreate(savedInstanceState);
        SuiteChrome.installEdgeToEdgeBars(this);
        SuiteChrome.installBackGesture(this);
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
