package com.hackabi.office;

import android.app.Activity;
import android.app.ActivityManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.media.projection.MediaProjectionManager;
import android.os.Build;
import android.util.Rational;

import androidx.appcompat.app.AppCompatActivity;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import java.lang.ref.WeakReference;

/**
 * Meet capabilities a WebView cannot provide on its own.
 *
 * Android WebViews never expose getDisplayMedia, so the web layer's screen
 * share button is hidden there. This plugin supplies the same capability with
 * MediaProjection: the capture service emits JPEG frames, the web layer draws
 * them into a canvas and publishes the canvas stream over the existing SFU
 * path. PiP is the same activity's WebView in a small floating window, so no
 * draw-over-other-apps permission is needed.
 *
 * Registered in MainActivity and AppTaskActivity; wired in
 * server/frontend/src/utils/native.ts and apps/meet/utils/nativeScreenShare.ts.
 */
@CapacitorPlugin(name = "MeetNative")
public class MeetNativePlugin extends Plugin {

    private static final int REQUEST_SCREEN_CAPTURE = 9021;
    // The WebView that asked for capture owns the frame listener. Tracking the
    // last plugin instance loaded would send frames to another app task's
    // WebView when the suite runs in more than one Activity.
    private static WeakReference<MeetNativePlugin> sharing = new WeakReference<>(null);
    private PluginCall pendingShare;

    /** Called by MeetScreenCaptureService for every captured frame. */
    public static void emitFrame(String jpegBase64) {
        MeetNativePlugin plugin = sharing.get();
        if (plugin == null) return;
        JSObject data = new JSObject();
        data.put("data", jpegBase64);
        plugin.notifyListeners("screenFrame", data);
    }

    /**
     * Capture could not start (or stopped). Without this the page keeps a live
     * canvas track that never receives a frame, which remote peers see as a
     * black tile.
     */
    public static void emitError(String message) {
        MeetNativePlugin plugin = sharing.get();
        if (plugin == null) return;
        JSObject data = new JSObject();
        data.put("message", message);
        plugin.notifyListeners("screenShareError", data);
    }

    @PluginMethod
    public void screenShareSupported(PluginCall call) {
        JSObject ret = new JSObject();
        ret.put("supported", Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q
                && getContext().getSystemService(Context.MEDIA_PROJECTION_SERVICE) != null);
        call.resolve(ret);
    }

    /** Ask for MediaProjection consent, then start the foreground capture service. */
    @PluginMethod
    public void startScreenShare(PluginCall call) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) {
            call.reject("screen share needs Android 10 or later");
            return;
        }
        MediaProjectionManager manager =
                (MediaProjectionManager) getContext().getSystemService(Context.MEDIA_PROJECTION_SERVICE);
        if (manager == null) {
            call.reject("screen capture is not available on this device");
            return;
        }
        pendingShare = call;
        // Plugin methods run on Capacitor's plugin thread; the permission UI
        // must be started from the main thread.
        getBridge().executeOnMainThread(() ->
                getActivity().startActivityForResult(manager.createScreenCaptureIntent(), REQUEST_SCREEN_CAPTURE));
    }

    @Override
    public void handleOnActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode != REQUEST_SCREEN_CAPTURE) {
            super.handleOnActivityResult(requestCode, resultCode, data);
            return;
        }
        PluginCall call = pendingShare;
        pendingShare = null;
        if (call == null) return;
        if (resultCode != Activity.RESULT_OK || data == null) {
            call.reject("screen capture permission denied");
            return;
        }
        // This callback runs on the instance whose WebView started the share.
        sharing = new WeakReference<>(this);
        Intent service = new Intent(getContext(), MeetScreenCaptureService.class);
        service.putExtra(MeetScreenCaptureService.EXTRA_PROJECTION_DATA, data);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            getContext().startForegroundService(service);
        } else {
            getContext().startService(service);
        }
        JSObject ret = new JSObject();
        ret.put("started", true);
        call.resolve(ret);
    }

    @PluginMethod
    public void stopScreenShare(PluginCall call) {
        sharing = new WeakReference<>(null);
        Intent service = new Intent(getContext(), MeetScreenCaptureService.class);
        service.setAction(MeetScreenCaptureService.ACTION_STOP);
        getContext().startService(service);
        JSObject ret = new JSObject();
        ret.put("stopped", true);
        call.resolve(ret);
    }

    @PluginMethod
    public void pictureInPictureSupported(PluginCall call) {
        JSObject ret = new JSObject();
        ret.put("supported", Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                && getActivity().getPackageManager().hasSystemFeature(PackageManager.FEATURE_PICTURE_IN_PICTURE));
        call.resolve(ret);
    }

    /**
     * Enable Android 12+ auto-enter PiP: when the user leaves the app during a
     * call, the system floats the WebView without an extra tap.
     */
    @PluginMethod
    public void enableAutoPictureInPicture(PluginCall call) {
        Activity activity = getActivity();
        if (activity == null) {
            call.reject("no activity to minimise");
            return;
        }
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O
                || !activity.getPackageManager().hasSystemFeature(PackageManager.FEATURE_PICTURE_IN_PICTURE)) {
            call.reject("picture-in-picture is not supported here");
            return;
        }
        android.app.PictureInPictureParams.Builder builder =
                new android.app.PictureInPictureParams.Builder()
                        .setAspectRatio(new Rational(16, 9));
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            builder.setAutoEnterEnabled(true);
        }
        final android.app.PictureInPictureParams params = builder.build();
        getBridge().executeOnMainThread(() -> {
            try {
                activity.setPictureInPictureParams(params);
                JSObject ret = new JSObject();
                ret.put("enabled", true);
                call.resolve(ret);
            } catch (Exception e) {
                call.reject("could not enable automatic picture-in-picture: " + e.getMessage());
            }
        });
    }

    /** Put this activity (and its WebView) into Android's picture-in-picture mode. */
    @PluginMethod
    public void enterPictureInPicture(PluginCall call) {
        Activity activity = getActivity();
        if (activity == null) {
            call.reject("no activity to minimise");
            return;
        }
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O
                || !activity.getPackageManager().hasSystemFeature(PackageManager.FEATURE_PICTURE_IN_PICTURE)) {
            call.reject("picture-in-picture is not supported here");
            return;
        }
        if (activity.isFinishing() || activity.isDestroyed()) {
            call.reject("the meeting window is closing");
            return;
        }
        int width = Math.max(1, call.getInt("width", 16));
        int height = Math.max(1, call.getInt("height", 9));
        android.app.PictureInPictureParams params =
                new android.app.PictureInPictureParams.Builder()
                        .setAspectRatio(new Rational(width, height))
                        .build();
        // Capacitor invokes plugin methods off the main thread. Android only
        // enters PiP when called from the main thread; from the plugin thread
        // it returns false with no explanation, which is why the old build
        // always showed "this device can't perform this feature".
        getBridge().executeOnMainThread(() -> {
            try {
                if (!activity.enterPictureInPictureMode(params)) {
                    call.reject("Android refused picture-in-picture (app not in the foreground or PiP disabled)");
                    return;
                }
                JSObject ret = new JSObject();
                ret.put("entered", true);
                call.resolve(ret);
            } catch (Exception e) {
                call.reject("could not enter picture-in-picture: " + e.getMessage());
            }
        });
    }
}
