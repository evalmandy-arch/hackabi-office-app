package com.hackabi.office;

import android.app.Activity;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Point;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.Image;
import android.media.ImageReader;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.util.Base64;
import android.util.DisplayMetrics;
import android.view.WindowManager;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;

/**
 * Foreground screen-capture service for Meet on Android.
 *
 * MediaProjection needs a foreground service on Android 10+. The service emits
 * downscaled JPEG frames; the web layer paints them into a canvas and publishes
 * that canvas's MediaStream through the normal screen-share path. Nothing here
 * signs in, reads files, or touches Drive — only pixels the user just granted.
 */
public class MeetScreenCaptureService extends Service {

    public static final String ACTION_STOP = "org.hackabi.office.meet.STOP_CAPTURE";
    public static final String EXTRA_PROJECTION_DATA = "org.hackabi.office.meet.PROJECTION_DATA";

    private static final String CHANNEL = "meet_screen_capture";
    private static final int NOTIFICATION_ID = 9021;
    // Bound the LONG edge, not a fixed 960x540 box. A portrait phone (e.g.
    // 1080x2400) used to be squeezed to 240x540 and looked unreadable; now it
    // becomes 576x1280 and keeps the device's aspect ratio.
    private static final int MAX_LONG_EDGE = 1280;
    private static final long FRAME_INTERVAL_MS = 66; // 15 fps

    private MediaProjection projection;
    private VirtualDisplay virtualDisplay;
    private ImageReader imageReader;
    private HandlerThread thread;
    private Handler handler;
    private long lastEmitted;
    private boolean released;
    private boolean announcedFirstFrame;

    @Override
    public void onCreate() {
        super.onCreate();
        createChannel();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && ACTION_STOP.equals(intent.getAction())) {
            stopSelf();
            return START_NOT_STICKY;
        }
        if (projection != null) return START_STICKY;
        released = false;
        announcedFirstFrame = false;
        MeetNativePlugin.emitStage("service_onstart");

        Intent data = intent == null ? null : intent.getParcelableExtra(EXTRA_PROJECTION_DATA);
        if (data == null) {
            stopSelf();
            return START_NOT_STICKY;
        }
        try {
            // Android 14+ requires the foreground service of type
            // mediaProjection to be running before MediaProjection is obtained.
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                startForeground(NOTIFICATION_ID, notification(),
                        android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION);
            } else {
                startForeground(NOTIFICATION_ID, notification());
            }
            MediaProjectionManager manager =
                    (MediaProjectionManager) getSystemService(Context.MEDIA_PROJECTION_SERVICE);
            projection = manager.getMediaProjection(Activity.RESULT_OK, data);
            if (projection == null) {
                fail("Android did not return a screen capture session");
                return START_NOT_STICKY;
            }
            MeetNativePlugin.emitStage("projection_created");

            thread = new HandlerThread("MeetScreenCapture");
            thread.start();
            handler = new Handler(thread.getLooper());

            // Android 14 (API 34) throws from createVirtualDisplay() when no
            // callback is registered first. Registering it also tells the web
            // layer when the user stops the share from the system UI.
            projection.registerCallback(new MediaProjection.Callback() {
                @Override
                public void onStop() {
                    release();
                    stopSelf();
                }
            }, handler);

            Point size = new Point();
            WindowManager wm = (WindowManager) getSystemService(Context.WINDOW_SERVICE);
            wm.getDefaultDisplay().getRealSize(size);
            float scale = Math.min(1f, (float) MAX_LONG_EDGE / Math.max(size.x, size.y));
            int width = Math.max(2, Math.round(size.x * scale / 2) * 2);
            int height = Math.max(2, Math.round(size.y * scale / 2) * 2);

            DisplayMetrics metrics = getResources().getDisplayMetrics();
            imageReader = ImageReader.newInstance(width, height, android.graphics.PixelFormat.RGBA_8888, 3);
            imageReader.setOnImageAvailableListener(reader -> emitLatest(), handler);
            virtualDisplay = projection.createVirtualDisplay(
                    "HackabiMeetCapture", width, height, metrics.densityDpi,
                    DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
                    imageReader.getSurface(), null, handler);
            MeetNativePlugin.emitStage("display_created_" + width + "x" + height);

            // A projection can be created and still never mirror (for example
            // when the OS rejects the session silently). Without this the page
            // waits out its full timeout holding a live, frame-less track.
            handler.postDelayed(() -> {
                if (lastEmitted == 0 && projection != null) {
                    fail("Android produced no screen frames (capture stopped after display_created)");
                }
            }, 3000);
        } catch (Exception e) {
            fail(e.getClass().getSimpleName() + ": " + e.getMessage());
        }
        return START_STICKY;
    }

    private void emitLatest() {
        if (imageReader == null) return;
        Image image = null;
        try {
            image = imageReader.acquireLatestImage();
            if (image == null) return;
            long now = System.currentTimeMillis();
            if (now - lastEmitted < FRAME_INTERVAL_MS) return;
            lastEmitted = now;

            Image.Plane plane = image.getPlanes()[0];
            ByteBuffer buffer = plane.getBuffer();
            int width = image.getWidth();
            int height = image.getHeight();
            int rowStride = plane.getRowStride();
            int pixelStride = plane.getPixelStride();
            int[] pixels = new int[width * height];
            for (int y = 0; y < height; y++) {
                int row = y * rowStride;
                for (int x = 0; x < width; x++) {
                    int i = row + x * pixelStride;
                    int r = buffer.get(i) & 0xff;
                    int g = buffer.get(i + 1) & 0xff;
                    int b = buffer.get(i + 2) & 0xff;
                    pixels[y * width + x] = 0xff000000 | (r << 16) | (g << 8) | b;
                }
            }
            Bitmap frame = Bitmap.createBitmap(pixels, width, height, Bitmap.Config.ARGB_8888);
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            frame.compress(Bitmap.CompressFormat.JPEG, 80, out);
            if (!announcedFirstFrame) {
                announcedFirstFrame = true;
                MeetNativePlugin.emitStage("first_frame");
            }
            MeetNativePlugin.emitFrame(Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP));
        } catch (Exception ignored) {
            // A dropped frame is harmless; the next one arrives in ~66ms.
        } finally {
            if (image != null) image.close();
        }
    }

    private void createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel channel =
                    new NotificationChannel(CHANNEL, "Meet screen share", NotificationManager.IMPORTANCE_LOW);
            NotificationManager manager =
                    (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
            if (manager != null) manager.createNotificationChannel(channel);
        }
    }

    private Notification notification() {
        Notification.Builder builder = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                ? new Notification.Builder(this, CHANNEL)
                : new Notification.Builder(this);
        return builder
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle("Sharing your screen in Meet")
                .setContentText("Tap the notification to return to the meeting")
                .setOngoing(true)
                .build();
    }

    /**
     * Tell the page why capture died instead of leaving it on a live-but-empty
     * track until the web-side timeout. Silence here is what made a broken
     * projection look like a black screen.
     */
    private void fail(String reason) {
        MeetNativePlugin.emitError(reason);
        release();
        stopSelf();
    }

    private void release() {
        // onStop can arrive while we are already releasing; projection.stop()
        // then re-enters. One release is enough.
        if (released) return;
        released = true;
        if (imageReader != null) imageReader.setOnImageAvailableListener(null, null);
        if (virtualDisplay != null) virtualDisplay.release();
        if (projection != null) projection.stop();
        if (thread != null) thread.quitSafely();
        imageReader = null;
        virtualDisplay = null;
        projection = null;
        thread = null;
        handler = null;
    }

    @Override
    public void onDestroy() {
        stopForeground(STOP_FOREGROUND_REMOVE);
        release();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
