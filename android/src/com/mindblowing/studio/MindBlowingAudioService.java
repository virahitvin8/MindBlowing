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
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;
import java.util.Random;

public class MindBlowingAudioService extends Service {
    public static final String ACTION_APPLY_MODE = "com.mindblowing.studio.APPLY_MODE";
    public static final String ACTION_STOP = "com.mindblowing.studio.STOP";
    public static final String EXTRA_MODE = "mode";
    public static final String EXTRA_VIDEO = "video";
    public static final String EXTRA_BOOST = "boost";
    public static final String EXTRA_GLOW = "glow";
    public static final String EXTRA_CAL_BASS = "cal_bass";
    public static final String EXTRA_CAL_MID = "cal_mid";
    public static final String EXTRA_CAL_TREBLE = "cal_treble";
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
    private float audioEnergy = 0.0f;
    private float avgEnergy = 0.0f;
    private final Random rng = new Random();
    private final List<float[]> dustParticles = new ArrayList<>(); // x, y, vx, vy, sz, hue, life, maxLife

    private final Runnable animRunnable = new Runnable() {
        @Override
        public void run() {
            if (overlayView != null && ("psychedelic".equals(activeVideo) || glowEnabled)) {
                if (audioEnergy > 0.02f || "psychedelic".equals(activeVideo)) {
                    huePhase = (huePhase + 1.5f + audioEnergy * 6.0f) % 360f;
                    wavePhase = (wavePhase + 0.05f + audioEnergy * 0.22f) % 25.1327f;
                }
                if (glowEnabled && audioEnergy > 0.02f) {
                    avgEnergy = avgEnergy * 0.90f + audioEnergy * 0.10f;
                    boolean beat = audioEnergy > Math.max(0.08f, avgEnergy * 1.28f);
                    spawnDust(beat, overlayView.getWidth(), overlayView.getHeight());
                }
                updateDust();
                overlayView.invalidate();
                handler.postDelayed(this, 33);
            }
        }
    };

    private void spawnDust(boolean beat, int w, int h) {
        if (w <= 0 || h <= 0 || dustParticles.size() > 110) return;
        int count = beat ? (4 + (int) (audioEnergy * 12)) : (rng.nextFloat() < audioEnergy * 0.9f ? 1 : 0);
        for (int i = 0; i < count; i++) {
            int edge = rng.nextInt(4);
            float pos = rng.nextFloat();
            float spd = (2.4f + audioEnergy * 7.5f) * (beat ? 1.5f : 0.75f);
            float x, y, vx, vy;
            if (edge == 0) { x = pos * w; y = 4f + rng.nextFloat() * 18f; vx = (rng.nextFloat() - 0.5f) * 2.0f; vy = spd; }
            else if (edge == 1) { x = w - (4f + rng.nextFloat() * 18f); y = pos * h; vx = -spd; vy = (rng.nextFloat() - 0.5f) * 2.0f; }
            else if (edge == 2) { x = pos * w; y = h - (4f + rng.nextFloat() * 18f); vx = (rng.nextFloat() - 0.5f) * 2.0f; vy = -spd; }
            else { x = 4f + rng.nextFloat() * 18f; y = pos * h; vx = spd; vy = (rng.nextFloat() - 0.5f) * 2.0f; }
            float sz = (2.5f + rng.nextFloat() * 4.5f) * (beat ? 1.25f : 0.9f);
            float life = 22f + rng.nextFloat() * 24f;
            float pHue = (huePhase + (rng.nextFloat() - 0.5f) * 110f + 360f) % 360f;
            dustParticles.add(new float[]{x, y, vx, vy, sz, pHue, life, life});
        }
    }

    private void updateDust() {
        Iterator<float[]> it = dustParticles.iterator();
        while (it.hasNext()) {
            float[] p = it.next();
            p[0] += p[2]; p[1] += p[3];
            p[2] *= 0.97f; p[3] *= 0.97f;
            p[6] -= 1f;
            if (p[6] <= 0f) it.remove();
        }
    }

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
            if (intent.hasExtra(EXTRA_CAL_BASS)) {
                applyCustomCalibration(
                    intent.getIntExtra(EXTRA_CAL_BASS, 50),
                    intent.getIntExtra(EXTRA_CAL_MID, 50),
                    intent.getIntExtra(EXTRA_CAL_TREBLE, 50)
                );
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

            // Safe psychoacoustic boost (max 850 mB) so low-quality speakers never crackle
            int extraGainMb = Math.round(((boostPercent - 100) / 100.0f) * 850.0f);

            if ("woofer200".equals(mode)) {
                setFx(650, 550, Math.max(550, extraGainMb));
                for (short i = 0; i < bands; i++) {
                    short lvl = (i == 0) ? (short) (max * 0.45) : (i == 1 ? (short) (max * 0.62) : (i >= bands - 2 ? (short) (max * 0.55) : (short) (max * 0.25)));
                    equalizer.setBandLevel(i, lvl);
                }
            } else if ("theater3d".equals(mode)) {
                setFx(500, 850, Math.max(450, extraGainMb));
                if (reverb != null) reverb.setPreset(PresetReverb.PRESET_LARGEHALL);
                for (short i = 0; i < bands; i++) {
                    short lvl = (i == 0 || i >= bands - 2) ? (short) (max * 0.50) : (short) (max * 0.30);
                    equalizer.setBandLevel(i, lvl);
                }
            } else if ("harman_oe".equals(mode)) {
                setFx(450, 450, Math.max(350, extraGainMb));
                for (short i = 0; i < bands; i++) {
                    short lvl = (i == 0) ? (short) (max * 0.45) : (i == bands - 1 ? (short) (max * 0.45) : (short) (max * 0.15));
                    equalizer.setBandLevel(i, lvl);
                }
            } else if ("harman_ie".equals(mode)) {
                setFx(500, 400, Math.max(350, extraGainMb));
                for (short i = 0; i < bands; i++) {
                    short lvl = (i == 0 || i >= bands - 2) ? (short) (max * 0.50) : (short) (max * 0.20);
                    equalizer.setBandLevel(i, lvl);
                }
            } else if ("crossfeed".equals(mode)) {
                setFx(250, 750, Math.max(300, extraGainMb));
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (short) (max * 0.20));
            } else if ("upbeat".equals(mode)) {
                setFx(600, 650, Math.max(550, extraGainMb));
                for (short i = 0; i < bands; i++) {
                    short lvl = (i == 0 || i == 1) ? (short) (max * 0.55) : (i >= bands - 2 ? (short) (max * 0.60) : (short) (max * 0.35));
                    equalizer.setBandLevel(i, lvl);
                }
            } else if ("hyper".equals(mode)) {
                setFx(650, 800, Math.max(600, extraGainMb));
                for (short i = 0; i < bands; i++) {
                    short lvl = (i == 0 || i == bands - 1) ? (short) (max * 0.60) : (short) (max * 0.35);
                    equalizer.setBandLevel(i, lvl);
                }
            } else if ("chill".equals(mode)) {
                setFx(550, 600, Math.max(350, extraGainMb));
                if (reverb != null) { reverb.setEnabled(true); reverb.setPreset(PresetReverb.PRESET_MEDIUMHALL); }
                for (short i = 0; i < bands; i++) {
                    short lvl = (i <= 1) ? (short) (max * 0.55) : (i >= bands - 1 ? (short) (max * 0.15) : (short) (max * 0.25));
                    equalizer.setBandLevel(i, lvl);
                }
            } else if ("hall".equals(mode)) {
                setFx(450, 750, Math.max(400, extraGainMb));
                if (reverb != null) reverb.setPreset(PresetReverb.PRESET_LARGEROOM);
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (short) (max * 0.28));
            } else if ("clear".equals(mode)) {
                setFx(350, 400, Math.max(350, extraGainMb));
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (i == 0 || i >= bands - 2) ? (short) (max * 0.45) : (short) (max * 0.25));
            } else if ("deep".equals(mode)) {
                setFx(620, 350, Math.max(400, extraGainMb));
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (i == 0) ? (short) (max * 0.50) : (i == 1 ? (short) (max * 0.55) : (short) (max * 0.15)));
            } else if ("heavy".equals(mode)) {
                setFx(680, 550, Math.max(550, extraGainMb));
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (i <= 1) ? (short) (max * 0.58) : (i == bands - 1 ? (short) (max * 0.45) : (short) (max * 0.20)));
            } else if ("spatial".equals(mode)) {
                setFx(350, 850, Math.max(300, extraGainMb));
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (short) (max * 0.25));
            } else if ("vocal".equals(mode)) {
                setFx(150, 250, Math.max(400, extraGainMb));
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (i >= 1 && i <= bands - 2) ? (short) (max * 0.50) : (short) (min * 0.15));
            } else if ("club".equals(mode)) {
                setFx(620, 700, Math.max(500, extraGainMb));
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (i == 0 || i == bands - 1) ? (short) (max * 0.55) : (short) (max * 0.20));
            } else {
                setFx(0, 0, 0);
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (short) 0);
            }

            // Anti-Crackle Multiband Compression + Strict -2.0 dBFS Limiter on API 28+
            if (Build.VERSION.SDK_INT >= 28 && dynamics != null && enabled) {
                DynamicsProcessing.MbcBand mbcBass = new DynamicsProcessing.MbcBand(
                    true, 180.0f, 3.0f, 60.0f, 4.5f, -14.0f, 4.0f, -6.0f, 0.0f, 0.0f, 0.0f
                );
                dynamics.setMbcBandAllChannelsTo(0, mbcBass);
                DynamicsProcessing.Limiter lim = new DynamicsProcessing.Limiter(
                    true, true, 0, 0.5f, 60.0f, 10.0f, -2.0f, -1.5f
                );
                dynamics.setLimiterAllChannelsTo(lim);
            }

            updateNotification();
        } catch (Throwable ignored) {}
    }

    private void applyCustomCalibration(int bassPct, int midPct, int treblePct) {
        try {
            if (equalizer == null) initEffects();
            short bands = equalizer != null ? equalizer.getNumberOfBands() : 0;
            short[] range = equalizer != null ? equalizer.getBandLevelRange() : new short[]{-1500, 1500};
            short min = range[0];
            short max = range[1];
            if (equalizer != null) equalizer.setEnabled(true);
            if (bassBoost != null) {
                bassBoost.setEnabled(true);
                bassBoost.setStrength((short) Math.min(650, Math.round(bassPct * 6.5f)));
            }
            for (short i = 0; i < bands; i++) {
                int pct = (i <= 1) ? Math.min(75, bassPct) : (i >= bands - 2 ? treblePct : midPct);
                short lvl = (short) (min + ((pct / 100.0f) * (max - min)));
                equalizer.setBandLevel(i, lvl);
            }
            if (Build.VERSION.SDK_INT >= 28 && dynamics != null) {
                dynamics.setEnabled(true);
                DynamicsProcessing.MbcBand mbcBass = new DynamicsProcessing.MbcBand(
                    true, 180.0f, 3.0f, 60.0f, 4.5f, -14.0f, 4.0f, -6.0f, 0.0f, 0.0f, 0.0f
                );
                dynamics.setMbcBandAllChannelsTo(0, mbcBass);
                DynamicsProcessing.Limiter lim = new DynamicsProcessing.Limiter(
                    true, true, 0, 0.5f, 60.0f, 10.0f, -2.0f, -1.5f
                );
                dynamics.setLimiterAllChannelsTo(lim);
            }
            activeMode = "custom";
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
                    float target = (rms < 0.012f) ? 0.0f : Math.min(1.0f, (rms - 0.012f) * 4.5f);
                    if (target > audioEnergy) {
                        audioEnergy = audioEnergy * 0.45f + target * 0.55f;
                    } else {
                        audioEnergy = audioEnergy * 0.85f + target * 0.15f;
                    }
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

            // Music-Gated Liquid Neon Energy Waves around all 4 edges (only visible when music plays)
            if (glowEnabled && audioEnergy > 0.02f) {
                float lvl = audioEnergy;
                float maxDepth = Math.min(w, h) * (0.02f + lvl * 0.10f);
                int baseAlpha = Math.min(245, (int) (55 + lvl * 195));
                int steps = 36;
                paint.setShader(null);
                paint.setStyle(Paint.Style.STROKE);
                paint.setStrokeCap(Paint.Cap.ROUND);
                paint.setStrokeJoin(Paint.Join.ROUND);

                for (int layer = 0; layer < 2; layer++) {
                    float freq = 3.0f + layer * 2.5f;
                    float spd = 1.0f + layer * 0.6f;
                    float lHue = (huePhase + layer * 100f) % 360f;
                    int lAlpha = (layer == 0) ? baseAlpha : (int) (baseAlpha * 0.65f);
                    float sw = (4.5f + lvl * 5.0f) * ((layer == 0) ? 1.0f : 0.7f);

                    Path topP = new Path(), botP = new Path(), leftP = new Path(), rightP = new Path();
                    for (int i = 0; i <= steps; i++) {
                        float t = i / (float) steps;
                        float env = (float) Math.sin(t * Math.PI) * 0.35f + 0.65f;
                        float a1 = maxDepth * env * (0.5f + 0.5f * (float) Math.sin(t * 6.28318f * freq + wavePhase * spd + layer));
                        float a2 = maxDepth * env * (0.5f + 0.5f * (float) Math.cos(t * 6.28318f * freq - wavePhase * spd + layer));
                        if (i == 0) {
                            topP.moveTo(t * w, a1);
                            botP.moveTo(t * w, h - a2);
                            leftP.moveTo(a1, t * h);
                            rightP.moveTo(w - a2, t * h);
                        } else {
                            topP.lineTo(t * w, a1);
                            botP.lineTo(t * w, h - a2);
                            leftP.lineTo(a1, t * h);
                            rightP.lineTo(w - a2, t * h);
                        }
                    }

                    Path[] paths = new Path[]{topP, botP, leftP, rightP};
                    float[] hues = new float[]{lHue, (lHue + 160f) % 360f, (lHue + 80f) % 360f, (lHue + 240f) % 360f};
                    for (int p = 0; p < 4; p++) {
                        int aura = Color.HSVToColor((int) (lAlpha * 0.22f), new float[]{hues[p], 1.0f, 1.0f});
                        int mid = Color.HSVToColor((int) (lAlpha * 0.55f), new float[]{hues[p], 1.0f, 1.0f});
                        int core = Color.HSVToColor(lAlpha, new float[]{hues[p], Math.max(0.4f, 1.0f - lvl * 0.4f), 1.0f});

                        paint.setColor(aura);
                        paint.setStrokeWidth(sw * 4.2f);
                        canvas.drawPath(paths[p], paint);

                        paint.setColor(mid);
                        paint.setStrokeWidth(sw * 1.9f);
                        canvas.drawPath(paths[p], paint);

                        paint.setColor(core);
                        paint.setStrokeWidth(sw);
                        canvas.drawPath(paths[p], paint);
                    }
                }
                paint.setStyle(Paint.Style.FILL);
            }

            // Beat-reactive glowing dust / sprinkle particles
            if (glowEnabled && !dustParticles.isEmpty()) {
                paint.setShader(null);
                paint.setStyle(Paint.Style.FILL);
                for (float[] p : dustParticles) {
                    float frac = p[6] / p[7];
                    float twinkle = 0.65f + 0.35f * (float) Math.sin(wavePhase * 2.0f + p[0] * 0.04f);
                    int pa = Math.min(255, (int) (frac * twinkle * 235));
                    paint.setColor(Color.HSVToColor((int) (pa * 0.28f), new float[]{p[5], 0.85f, 1.0f}));
                    canvas.drawCircle(p[0], p[1], p[4] * 2.5f, paint);
                    paint.setColor(Color.HSVToColor(pa, new float[]{p[5], 0.5f, 1.0f}));
                    canvas.drawCircle(p[0], p[1], p[4], paint);
                }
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

        return b.setContentTitle("MindBlowing (" + boostPercent + "% Boost)")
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
