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
import android.graphics.Path;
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
    private float wavePhase = 0f;
    private float audioEnergy = 0.3f;

    private final Runnable animRunnable = new Runnable() {
        @Override
        public void run() {
            if (overlayView != null && ("psychedelic".equals(activeVideo) || glowEnabled)) {
                huePhase = (huePhase + 2.2f + audioEnergy * 5.0f) % 360f;
                wavePhase = (wavePhase + 0.08f + audioEnergy * 0.14f) % 6.283185f;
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
            if (reverb != null) reverb.setEnabled("theater3d".equals(mode) || "hall".equals(mode));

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
            } else if ("harman_oe".equals(mode)) {
                setFx(550, 500, Math.max(450, extraGainMb));
                for (short i = 0; i < bands; i++) {
                    short lvl = (i == 0) ? (short) (max * 0.65) : (i == bands - 1 ? (short) (max * 0.55) : (short) (max * 0.15));
                    equalizer.setBandLevel(i, lvl);
                }
            } else if ("harman_ie".equals(mode)) {
                setFx(650, 450, Math.max(450, extraGainMb));
                for (short i = 0; i < bands; i++) {
                    short lvl = (i == 0 || i >= bands - 2) ? (short) (max * 0.7) : (short) (max * 0.2);
                    equalizer.setBandLevel(i, lvl);
                }
            } else if ("crossfeed".equals(mode)) {
                setFx(300, 850, Math.max(350, extraGainMb));
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (short) (max * 0.25));
            } else if ("hall".equals(mode)) {
                setFx(500, 900, Math.max(500, extraGainMb));
                if (reverb != null) reverb.setPreset(PresetReverb.PRESET_LARGEROOM);
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (short) (max * 0.35));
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
            } else if ("imax".equals(activeVideo)) {
                paint.setShader(new LinearGradient(0, 0, 0, h, Color.argb(34, 255, 190, 120), Color.argb(34, 40, 80, 140), Shader.TileMode.CLAMP));
                canvas.drawRect(0, 0, w, h, paint);
            }

            // Full-Color Audio-Reactive Neural / PCB Circuit-Trace Tendrils from all edges
            if (glowEnabled) {
                float baseReach = Math.min(w, h) * (0.045f + audioEnergy * 0.14f);
                paint.setShader(null);
                paint.setStyle(Paint.Style.STROKE);
                paint.setStrokeCap(Paint.Cap.ROUND);
                paint.setStrokeJoin(Paint.Join.ROUND);

                for (int i = 0; i < 32; i++) {
                    int edge = i % 4;
                    float pos = ((i / 4) + 0.5f) / 8.0f;
                    float offset = i * 0.71f;
                    float pulse = 0.55f + 0.45f * (float) Math.sin(wavePhase + offset);
                    float reach = baseReach * pulse;
                    if (reach < 10f) continue;

                    float bend = ((i % 2 == 0) ? 1f : -1f) * (0.35f + (i % 3) * 0.15f);
                    float bdir = (i % 3 == 0) ? -1f : 1f;

                    float sx, sy, nx, ny, tx, ty;
                    if (edge == 0) { sx = pos * w; sy = 0f; nx = 0f; ny = 1f; tx = 1f; ty = 0f; }
                    else if (edge == 1) { sx = w; sy = pos * h; nx = -1f; ny = 0f; tx = 0f; ty = 1f; }
                    else if (edge == 2) { sx = pos * w; sy = h; nx = 0f; ny = -1f; tx = -1f; ty = 0f; }
                    else { sx = 0f; sy = pos * h; nx = 1f; ny = 0f; tx = 0f; ty = -1f; }

                    float p1x = sx + nx * reach * 0.35f;
                    float p1y = sy + ny * reach * 0.35f;
                    float p2x = p1x + (nx * 0.35f + tx * bend * 0.30f) * reach;
                    float p2y = p1y + (ny * 0.35f + ty * bend * 0.30f) * reach;
                    float p3x = p2x + nx * reach * 0.30f;
                    float p3y = p2y + ny * reach * 0.30f;

                    float b1x = p1x + (nx * 0.32f - tx * bdir * 0.38f) * reach;
                    float b1y = p1y + (ny * 0.32f - ty * bdir * 0.38f) * reach;
                    float b2x = b1x + nx * reach * 0.22f;
                    float b2y = b1y + ny * reach * 0.22f;

                    float h1 = (huePhase + i * 11f) % 360f;
                    int alpha = Math.min(245, (int) (95 + audioEnergy * 150 * pulse));
                    int col1 = Color.HSVToColor(alpha, new float[]{h1, 1.0f, 1.0f});
                    int glow1 = Color.HSVToColor((int) (alpha * 0.28f), new float[]{h1, 1.0f, 1.0f});

                    Path mainPath = new Path();
                    mainPath.moveTo(sx, sy);
                    mainPath.lineTo(p1x, p1y);
                    mainPath.lineTo(p2x, p2y);
                    mainPath.lineTo(p3x, p3y);

                    Path branchPath = new Path();
                    branchPath.moveTo(p1x, p1y);
                    branchPath.lineTo(b1x, b1y);
                    branchPath.lineTo(b2x, b2y);

                    float sw = 4.5f + audioEnergy * 3.5f;
                    paint.setStyle(Paint.Style.STROKE);
                    paint.setColor(glow1);
                    paint.setStrokeWidth(sw * 3.2f);
                    canvas.drawPath(mainPath, paint);
                    canvas.drawPath(branchPath, paint);

                    paint.setColor(col1);
                    paint.setStrokeWidth(sw);
                    canvas.drawPath(mainPath, paint);
                    paint.setStrokeWidth(sw * 0.72f);
                    canvas.drawPath(branchPath, paint);

                    paint.setStyle(Paint.Style.FILL);
                    canvas.drawCircle(p3x, p3y, sw * 1.35f, paint);
                    canvas.drawCircle(b2x, b2y, sw * 1.0f, paint);
                }
                paint.setStyle(Paint.Style.FILL);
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
