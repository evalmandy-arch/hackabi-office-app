package com.hackabi.office;

import android.app.Activity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.webkit.WebView;

import androidx.activity.OnBackPressedCallback;
import androidx.appcompat.app.AppCompatActivity;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsCompat;
import androidx.core.view.WindowInsetsControllerCompat;

import com.getcapacitor.Bridge;
import com.getcapacitor.BridgeActivity;

/**
 * The shell's window chrome, shared by the launcher and by every app task.
 *
 * Android 15 made apps draw under the system bars by default; Android 16
 * (this app's targetSdk) removed the opt-out entirely, so
 * {@code setDecorFitsSystemWindows(true)} in the activities is a no-op there
 * and the page paints behind the status and navigation bars. We ask the
 * framework to hand us the bars as insets instead: the content fills the
 * space between them, the book-ends become plain white window background
 * with dark glyphs, and nothing is ever drawn under a system bar.
 *
 * Back is owned by the same place for the same reason: in practice JS in the
 * page cannot be relied on to notice (the SPA ships in a web-only build on
 * some days), but "step back, and at the end of the page leave the app" is a
 * native concern, so the native side answers it.
 */
final class SuiteChrome {
    private SuiteChrome() {}

    /** Fit the content to the bars instead of painting behind them. */
    static void installEdgeToEdgeBars(Activity activity) {
        Window window = activity.getWindow();
        // No-op on SDK 35+, but it gives pre-API 30 devices the same behaviour.
        WindowCompat.setDecorFitsSystemWindows(window, false);

        View content = window.findViewById(android.R.id.content);
        if (content != null) {
            ViewCompat.setOnApplyWindowInsetsListener(content, (v, insets) -> {
                Insets bars = insets.getInsets(
                        WindowInsetsCompat.Type.systemBars() | WindowInsetsCompat.Type.displayCutout());
                v.setPadding(bars.left, bars.top, bars.right, bars.bottom);
                return WindowInsetsCompat.CONSUMED;
            });
            // The decor already laid itself out before the listener existed;
            // ask the framework to dispatch the insets again so the padding
            // lands on the first frame instead of the next rotation.
            ViewCompat.requestApplyInsets(content);
        }

        // Dark glyphs on a light bar: the bars stay the colour of the page
        // chrome (white window background, set in the theme).
        WindowInsetsControllerCompat controller =
                new WindowInsetsControllerCompat(window, window.getDecorView());
        controller.setAppearanceLightStatusBars(true);
        controller.setAppearanceLightNavigationBars(true);
        window.addFlags(WindowManager.LayoutParams.FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS);
        window.setStatusBarColor(0xffffffff);
        window.setNavigationBarColor(0xffffffff);
    }

    /**
     * Back: step through the WebView's history first (the editors push all
     * their navigation state onto it), then end where the user started:
     * finish the app task (the launcher is the task below) or minimise the
     * launcher itself to recents.
     */
    static void installBackGesture(AppCompatActivity activity) {
        activity
            .getOnBackPressedDispatcher()
            .addCallback(
                    activity,
                    new OnBackPressedCallback(true) {
                        @Override
                        public void handleOnBackPressed() {
                            WebView webView = null;
                            try {
                                Bridge bridge = ((BridgeActivity) activity).getBridge();
                                webView = bridge == null ? null : bridge.getWebView();
                            } catch (Exception ignored) {
                                // Not a bridge activity or the bridge is gone:
                                // finish the navigable part of the user flow.
                            }
                            if (webView != null && webView.canGoBack()) {
                                webView.goBack();
                                return;
                            }
                            if (activity instanceof AppTaskActivity) {
                                activity.finish();
                            } else {
                                activity.moveTaskToBack(true);
                            }
                        }
                    });
    }
}
