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
import java.util.Set;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.Collections;
import java.util.IdentityHashMap;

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
// Capacitor only forwards an activity result to the plugin that declares its
// request code. Without this, Android's consent answer went to Cordova and
// handleOnActivityResult never ran: capture stopped at "permission_requested".
@CapacitorPlugin(name = "MeetNative", requestCodes = { 9021 })
public class MeetNativePlugin extends Plugin {

    private static final int REQUEST_SCREEN_CAPTURE = 9021;
    // The WebView that asked for capture owns the frame listener. Tracking the
    // last plugin instance loaded would send frames to another app task's
    // WebView when the suite runs in more than one Activity.
    private static WeakReference<MeetNativePlugin> sharing = new WeakReference<>(null);
    // More than one WebView can be alive (launcher task + app tasks). A weak
    // reference to "the last one that asked" used to be enough until the
    // consent result was delivered to a different instance: frames and errors
    // then went to a WebView that was not listening. Deliver to every live
    // plugin instance; the page that is actually sharing is the only listener.
    private static final CopyOnWriteArrayList<WeakReference<MeetNativePlugin>> instances =
            new CopyOnWriteArrayList<>();
    private PluginCall pendingShare;

    public MeetNativePlugin() {
        instances.add(new WeakReference<>(this));
    }

    private static void notifyShareEvent(String event, JSObject data) {
        Set<MeetNativePlugin> targets = Collections.newSetFromMap(new IdentityHashMap<MeetNativePlugin, Boolean>());
        MeetNativePlugin owner = sharing.get();
        if (owner != null) targets.add(owner);
        for (WeakReference<MeetNativePlugin> ref : instances) {
            MeetNativePlugin plugin = ref.get();
            if (plugin != null) targets.add(plugin);
        }
        for (MeetNativePlugin plugin : targets) plugin.notifyListeners(event, data);
    }

    /** Progress marker so the page can say exactly where Android stopped. */
    public static void emitStage(String stage) {
        JSObject data = new JSObject();
        data.put("stage", stage);
        notifyShareEvent("screenShareStatus", data);
    }

    /** Called by MeetScreenCaptureService for every captured frame. */
    public static void emitFrame(String jpegBase64) {
        JSObject data = new JSObject();
        data.put("data", jpegBase64);
        notifyShareEvent("screenFrame", data);
    }

    /**
     * Capture could not start (or stopped). Without this the page keeps a live
     * canvas track that never receives a frame, which remote peers see as a
     * black tile.
     */
    public static void emitError(String message) {
        JSObject data = new JSObject();
        data.put("message", message);
        notifyShareEvent("screenShareError", data);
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
        // Remember the WebView that asked before the system sheet takes over.
        // The activity result is not guaranteed to land on this same instance.
        sharing = new WeakReference<>(this);
        emitStage("permission_requested");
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
        emitStage("permission_granted");
        Intent service = new Intent(getContext(), MeetScreenCaptureService.class);
        service.putExtra(MeetScreenCaptureService.EXTRA_PROJECTION_DATA, data);
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                getContext().startForegroundService(service);
            } else {
                getContext().startService(service);
            }
        } catch (Exception e) {
            String reason = e.getClass().getSimpleName() + ": " + e.getMessage();
            emitError("Screen capture could not start: " + reason);
            call.reject(reason);
            return;
        }
        emitStage("service_started");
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
