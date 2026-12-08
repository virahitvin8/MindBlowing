package com.mindblowing.studio;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.graphics.Shader;
import android.media.audiofx.BassBoost;
import android.media.audiofx.DynamicsProcessing;
import android.media.audiofx.Equalizer;
import android.media.audiofx.LoudnessEnhancer;
import android.media.audiofx.PresetReverb;
import android.media.audiofx.Virtualizer;
import android.media.audiofx.Visualizer;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.provider.Settings;
import android.view.View;
import android.view.WindowManager;

public class MindBlowingAudioService extends Service {
    public static final String ACTION_APPLY_MODE = "com.mindblowing.studio.APPLY_MODE";
    public static final String ACTION_STOP = "com.mindblowing.studio.STOP";
    public static final String EXTRA_MODE = "mode";
    public static final String EXTRA_VIDEO = "video";
    public static final String EXTRA_BOOST = "boost";
    public static final String EXTRA_GLOW = "glow";
    private static final String CHANNEL_ID = "mindblowing_audio_engine";
    private static final int NOTIF_ID = 101;

    private static String activeMode = "woofer200";
    private static String activeVideo = "normal";
    private static int boostPercent = 160;
    private static boolean glowEnabled = false;
    private static boolean running = false;

    private Equalizer equalizer;
    private BassBoost bassBoost;
    private Virtualizer virtualizer;
    private LoudnessEnhancer loudness;
    private DynamicsProcessing dynamics;
    private PresetReverb reverb;
    private Visualizer audioVisualizer;

    private WindowManager windowManager;
    private VideoOverlayView overlayView;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private float huePhase = 0f;
    private float audioEnergy = 0.3f;

    private final Runnable animRunnable = new Runnable() {
        @Override
        public void run() {
            if (overlayView != null && ("psychedelic".equals(activeVideo) || glowEnabled)) {
                huePhase = (huePhase + 2.2f + audioEnergy * 5.0f) % 360f;
                overlayView.invalidate();
                handler.postDelayed(this, 40);
            }
        }
    };

    public static String getActiveMode() { return activeMode; }
    public static String getActiveVideo() { return activeVideo; }
    public static int getBoostPercent() { return boostPercent; }
    public static boolean isGlowEnabled() { return glowEnabled; }
    public static boolean isRunning() { return running; }

    @Override
    public void onCreate() {
        super.onCreate();
        running = true;
        windowManager = (WindowManager) getSystemService(WINDOW_SERVICE);
        initEffects();
        createNotificationChannel();
        startForeground(NOTIF_ID, buildNotification());
    }

    private void initEffects() {
        try {
            equalizer = new Equalizer(0, 0);
            equalizer.setEnabled(true);
            bassBoost = new BassBoost(0, 0);
            bassBoost.setEnabled(true);
            virtualizer = new Virtualizer(0, 0);
            virtualizer.setEnabled(true);
            loudness = new LoudnessEnhancer(0);
            loudness.setEnabled(true);
            reverb = new PresetReverb(0, 0);
            reverb.setPreset(PresetReverb.PRESET_NONE);
            reverb.setEnabled(false);
            if (Build.VERSION.SDK_INT >= 28) {
                DynamicsProcessing.Config.Builder cfg = new DynamicsProcessing.Config.Builder(
                    DynamicsProcessing.VARIANT_FAVOR_FREQUENCY_RESOLUTION, 2,
                    true, 4, true, 2, true, 4, true
                );
                dynamics = new DynamicsProcessing(0, 0, cfg.build());
                dynamics.setEnabled(true);
            }
        } catch (Throwable ignored) {}
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null) {
            if (ACTION_STOP.equals(intent.getAction())) {
                stopSelf();
                return START_NOT_STICKY;
            }
            if (intent.hasExtra(EXTRA_BOOST)) {
                boostPercent = Math.max(100, Math.min(200, intent.getIntExtra(EXTRA_BOOST, 160)));
                applyPreset(activeMode);
            }
            String mode = intent.getStringExtra(EXTRA_MODE);
            if (mode != null && !mode.isEmpty()) applyPreset(mode);
            String video = intent.getStringExtra(EXTRA_VIDEO);
            if (video != null && !video.isEmpty()) applyVideoMode(video);
            if (intent.hasExtra(EXTRA_GLOW)) {
                applyGlowMode(intent.getBooleanExtra(EXTRA_GLOW, false));
            }
        }
        return START_STICKY;
    }

    private void applyPreset(String mode) {
        activeMode = mode;
        try {
            if (equalizer == null) initEffects();
            short bands = equalizer != null ? equalizer.getNumberOfBands() : 0;
            short[] range = equalizer != null ? equalizer.getBandLevelRange() : new short[]{-1500, 1500};
            short min = range[0];
            short max = range[1];

            boolean enabled = !"flat".equals(mode);
            if (equalizer != null) equalizer.setEnabled(enabled);
            if (bassBoost != null) bassBoost.setEnabled(enabled);
            if (virtualizer != null) virtualizer.setEnabled(enabled);
            if (loudness != null) loudness.setEnabled(enabled);
            if (dynamics != null) dynamics.setEnabled(enabled);
            if (reverb != null) reverb.setEnabled("theater3d".equals(mode));

            // Map 100%..200% boost slider to 0..1400 mB LoudnessEnhancer gain
            int extraGainMb = Math.round(((boostPercent - 100) / 100.0f) * 1400.0f);

            if ("woofer200".equals(mode)) {
                setFx(1000, 650, Math.max(850, extraGainMb));
                for (short i = 0; i < bands; i++) {
                    short lvl = (i == 0) ? max : (i == 1 ? (short) (max * 0.75) : (i >= bands - 2 ? (short) (max * 0.7) : (short) (max * 0.25)));
                    equalizer.setBandLevel(i, lvl);
                }
            } else if ("theater3d".equals(mode)) {
                setFx(700, 1000, Math.max(600, extraGainMb));
                if (reverb != null) reverb.setPreset(PresetReverb.PRESET_LARGEHALL);
                for (short i = 0; i < bands; i++) {
                    short lvl = (i == 0 || i >= bands - 2) ? (short) (max * 0.8) : (short) (max * 0.4);
                    equalizer.setBandLevel(i, lvl);
                }
            } else if ("clear".equals(mode)) {
                setFx(450, 450, Math.max(450, extraGainMb));
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (i == 0 || i >= bands - 2) ? (short) (max * 0.65) : (short) (max * 0.3));
            } else if ("deep".equals(mode)) {
                setFx(950, 400, Math.max(500, extraGainMb));
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (i == 0) ? (short) (max * 0.95) : (i == 1 ? (short) (max * 0.65) : (short) (max * 0.15)));
            } else if ("heavy".equals(mode)) {
                setFx(1000, 650, Math.max(800, extraGainMb));
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (i <= 1) ? (short) (max * 0.95) : (i == bands - 1 ? (short) (max * 0.65) : (short) (max * 0.2)));
            } else if ("spatial".equals(mode)) {
                setFx(400, 950, Math.max(350, extraGainMb));
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (short) (max * 0.3));
            } else if ("vocal".equals(mode)) {
                setFx(200, 250, Math.max(500, extraGainMb));
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (i >= 1 && i <= bands - 2) ? (short) (max * 0.7) : (short) (min * 0.15));
            } else if ("club".equals(mode)) {
                setFx(850, 850, Math.max(700, extraGainMb));
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (i == 0 || i == bands - 1) ? (short) (max * 0.9) : (short) (max * 0.2));
            } else {
                setFx(0, 0, 0);
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (short) 0);
            }

            // Anti-clipping Limiter on API 28+ so 200% boost stays crystal clear on small speakers
            if (Build.VERSION.SDK_INT >= 28 && dynamics != null && enabled) {
                DynamicsProcessing.Limiter lim = new DynamicsProcessing.Limiter(
                    true, true, 0, 1.0f, 35.0f, 4.0f, -0.5f, 2.0f
                );
                dynamics.setLimiterAllChannelsTo(lim);
            }

            updateNotification();
        } catch (Throwable ignored) {}
    }

    private void applyVideoMode(String video) {
        activeVideo = video;
        refreshOverlayState();
    }

    private void applyGlowMode(boolean enabled) {
        glowEnabled = enabled;
        if (enabled) startVisualizer();
        else stopVisualizer();
        refreshOverlayState();
    }

    private void startVisualizer() {
        if (audioVisualizer != null) return;
        try {
            audioVisualizer = new Visualizer(0);
            audioVisualizer.setCaptureSize(Visualizer.getCaptureSizeRange()[0]);
            audioVisualizer.setDataCaptureListener(new Visualizer.OnDataCaptureListener() {
                @Override
                public void onWaveFormDataCapture(Visualizer v, byte[] wave, int rate) {
                    long sum = 0;
                    for (byte b : wave) {
                        int s = (b & 0xFF) - 128;
                        sum += s * s;
                    }
                    float rms = (float) Math.sqrt(sum / (double) Math.max(1, wave.length)) / 128.0f;
                    audioEnergy = audioEnergy * 0.6f + Math.min(1.0f, Math.max(0.2f, rms * 3.5f)) * 0.4f;
                }
                @Override
                public void onFftDataCapture(Visualizer v, byte[] fft, int rate) {}
            }, Visualizer.getMaxCaptureRate() / 2, true, false);
            audioVisualizer.setEnabled(true);
        } catch (Throwable ignored) {}
    }

    private void stopVisualizer() {
        if (audioVisualizer != null) {
            try { audioVisualizer.setEnabled(false); audioVisualizer.release(); } catch (Throwable ignored) {}
            audioVisualizer = null;
        }
    }

    private void refreshOverlayState() {
        handler.removeCallbacks(animRunnable);
        if ("normal".equals(activeVideo) && !glowEnabled) {
            removeOverlay();
            updateNotification();
            return;
        }
        if (Build.VERSION.SDK_INT >= 23 && !Settings.canDrawOverlays(this)) {
            updateNotification();
            return;
        }
        ensureOverlay();
        if (overlayView != null) overlayView.invalidate();
        if ("psychedelic".equals(activeVideo) || glowEnabled) handler.post(animRunnable);
        updateNotification();
    }

    private void ensureOverlay() {
        if (overlayView != null || windowManager == null) return;
        int type = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
            ? WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            : WindowManager.LayoutParams.TYPE_SYSTEM_OVERLAY;
        WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.MATCH_PARENT,
            type,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
            PixelFormat.TRANSLUCENT
        );
        overlayView = new VideoOverlayView(this);
        windowManager.addView(overlayView, lp);
    }

    private void removeOverlay() {
        if (overlayView != null && windowManager != null) {
            try { windowManager.removeView(overlayView); } catch (Throwable ignored) {}
            overlayView = null;
        }
    }

    private class VideoOverlayView extends View {
        private final Paint paint = new Paint();

        VideoOverlayView(Context ctx) { super(ctx); }

        @Override
        protected void onDraw(Canvas canvas) {
            int w = getWidth(), h = getHeight();
            if (w <= 0 || h <= 0) return;
            if ("psychedelic".equals(activeVideo)) {
                int c1 = Color.HSVToColor(46, new float[]{huePhase, 0.9f, 1.0f});
                int c2 = Color.HSVToColor(46, new float[]{(huePhase + 140f) % 360f, 0.9f, 1.0f});
                paint.setShader(new LinearGradient(0, 0, w, h, c1, c2, Shader.TileMode.CLAMP));
                canvas.drawRect(0, 0, w, h, paint);
            } else if ("neon".equals(activeVideo)) {
                paint.setShader(new LinearGradient(0, 0, w, h, Color.argb(45, 0, 245, 212), Color.argb(45, 241, 91, 181), Shader.TileMode.CLAMP));
                canvas.drawRect(0, 0, w, h, paint);
            } else if ("anaglyph3d".equals(activeVideo)) {
                paint.setShader(new LinearGradient(0, 0, w, 0, Color.argb(48, 255, 0, 40), Color.argb(48, 0, 235, 255), Shader.TileMode.CLAMP));
                canvas.drawRect(0, 0, w, h, paint);
            } else if ("cinema".equals(activeVideo)) {
                paint.setShader(null);
                paint.setColor(Color.argb(38, 255, 160, 60));
                canvas.drawRect(0, 0, w, h, paint);
            } else if ("crisp".equals(activeVideo)) {
                paint.setShader(null);
                paint.setColor(Color.argb(26, 120, 210, 255));
                canvas.drawRect(0, 0, w, h, paint);
            }

            // Full-Color Audio-Reactive Border Glow (transparent center for YouTube/VLC)
            if (glowEnabled) {
                float t = 18f + audioEnergy * 28f;
                int a = (int) (145 + audioEnergy * 100);
                int c1 = Color.HSVToColor(a, new float[]{huePhase, 1.0f, 1.0f});
                int c2 = Color.HSVToColor(a, new float[]{(huePhase + 120f) % 360f, 1.0f, 1.0f});
                int c3 = Color.HSVToColor(a, new float[]{(huePhase + 240f) % 360f, 1.0f, 1.0f});

                paint.setShader(new LinearGradient(0, 0, w, t, new int[]{c1, c2, c3}, null, Shader.TileMode.CLAMP));
                canvas.drawRect(0, 0, w, t, paint);

                paint.setShader(new LinearGradient(w, h, 0, h - t, new int[]{c1, c3, c2}, null, Shader.TileMode.CLAMP));
                canvas.drawRect(0, h - t, w, h, paint);

                paint.setShader(new LinearGradient(0, 0, t, h, new int[]{c1, c2}, null, Shader.TileMode.CLAMP));
                canvas.drawRect(0, t, t, h - t, paint);

                paint.setShader(new LinearGradient(w, h, w - t, 0, new int[]{c3, c1}, null, Shader.TileMode.CLAMP));
                canvas.drawRect(w - t, t, w, h - t, paint);
            }
        }
    }

    private void setFx(int bass, int virt, int gainMb) {
        try {
            if (bassBoost != null) bassBoost.setStrength((short) bass);
            if (virtualizer != null) virtualizer.setStrength((short) virt);
            if (loudness != null) loudness.setTargetGain(gainMb);
        } catch (Throwable ignored) {}
    }

    private void createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel ch = new NotificationChannel(CHANNEL_ID, "MindBlowing Background Engine", NotificationManager.IMPORTANCE_LOW);
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm != null) nm.createNotificationChannel(ch);
        }
    }

    private void updateNotification() {
        NotificationManager nm = getSystemService(NotificationManager.class);
        if (nm != null) nm.notify(NOTIF_ID, buildNotification());
    }

    private Notification buildNotification() {
        Intent openIntent = new Intent(this, MainActivity.class);
        PendingIntent openPi = PendingIntent.getActivity(this, 0, openIntent, PendingIntent.FLAG_IMMUTABLE);

        Intent stopIntent = new Intent(this, MindBlowingAudioService.class);
        stopIntent.setAction(ACTION_STOP);
        PendingIntent stopPi = PendingIntent.getService(this, 1, stopIntent, PendingIntent.FLAG_IMMUTABLE);

        Notification.Builder b = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
            ? new Notification.Builder(this, CHANNEL_ID)
            : new Notification.Builder(this);

        return b.setContentTitle("MindBlowing Studio (" + boostPercent + "% Boost)")
            .setContentText("Audio: " + activeMode.toUpperCase() + " | Video: " + activeVideo.toUpperCase())
            .setSmallIcon(R.drawable.ic_launcher)
            .setContentIntent(openPi)
            .addAction(new Notification.Action.Builder(null, "Stop", stopPi).build())
            .setOngoing(true)
            .build();
    }

    @Override
    public void onTaskRemoved(Intent rootIntent) {
        stopSelf();
        super.onTaskRemoved(rootIntent);
    }

    @Override
    public void onDestroy() {
        running = false;
        handler.removeCallbacks(animRunnable);
        stopVisualizer();
        removeOverlay();
        if (equalizer != null) equalizer.release();
        if (bassBoost != null) bassBoost.release();
        if (virtualizer != null) virtualizer.release();
        if (loudness != null) loudness.release();
        if (dynamics != null) dynamics.release();
        if (reverb != null) reverb.release();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }
}
