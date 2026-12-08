package com.mindblowing.studio;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.media.audiofx.BassBoost;
import android.media.audiofx.Equalizer;
import android.media.audiofx.LoudnessEnhancer;
import android.media.audiofx.Virtualizer;
import android.os.Build;
import android.os.IBinder;

public class MindBlowingAudioService extends Service {
    public static final String ACTION_APPLY_MODE = "com.mindblowing.studio.APPLY_MODE";
    public static final String ACTION_STOP = "com.mindblowing.studio.STOP";
    public static final String EXTRA_MODE = "mode";
    private static final String CHANNEL_ID = "mindblowing_audio_engine";
    private static final int NOTIF_ID = 101;

    private static String activeMode = "clear";
    private static boolean running = false;

    private Equalizer equalizer;
    private BassBoost bassBoost;
    private Virtualizer virtualizer;
    private LoudnessEnhancer loudness;

    public static String getActiveMode() {
        return activeMode;
    }

    public static boolean isRunning() {
        return running;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        running = true;
        initEffects();
        createNotificationChannel();
        startForeground(NOTIF_ID, buildNotification("Active Mode: " + activeMode.toUpperCase()));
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
        } catch (Throwable ignored) {
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null) {
            if (ACTION_STOP.equals(intent.getAction())) {
                stopSelf();
                return START_NOT_STICKY;
            }
            String mode = intent.getStringExtra(EXTRA_MODE);
            if (mode != null && !mode.isEmpty()) {
                applyPreset(mode);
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

            if ("clear".equals(mode)) {
                setFx(400, 450, 500);
                for (short i = 0; i < bands; i++) {
                    short lvl = (i == 0 || i >= bands - 2) ? (short) (max * 0.65) : (short) (max * 0.25);
                    equalizer.setBandLevel(i, lvl);
                }
            } else if ("deep".equals(mode)) {
                setFx(900, 400, 350);
                for (short i = 0; i < bands; i++) {
                    short lvl = (i == 0) ? (short) (max * 0.95) : (i == 1 ? (short) (max * 0.55) : (short) 0);
                    equalizer.setBandLevel(i, lvl);
                }
            } else if ("heavy".equals(mode)) {
                setFx(1000, 650, 750);
                for (short i = 0; i < bands; i++) {
                    short lvl = (i <= 1) ? (short) (max * 0.9) : (i == bands - 1 ? (short) (max * 0.6) : (short) (max * 0.2));
                    equalizer.setBandLevel(i, lvl);
                }
            } else if ("spatial".equals(mode)) {
                setFx(350, 950, 300);
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (short) (max * 0.25));
            } else if ("vocal".equals(mode)) {
                setFx(150, 250, 450);
                for (short i = 0; i < bands; i++) {
                    short lvl = (i >= 1 && i <= bands - 2) ? (short) (max * 0.6) : (short) (min * 0.2);
                    equalizer.setBandLevel(i, lvl);
                }
            } else if ("club".equals(mode)) {
                setFx(800, 800, 650);
                for (short i = 0; i < bands; i++) {
                    short lvl = (i == 0 || i == bands - 1) ? (short) (max * 0.85) : (short) (max * 0.15);
                    equalizer.setBandLevel(i, lvl);
                }
            } else if ("loudness".equals(mode)) {
                setFx(550, 400, 950);
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (short) (max * 0.45));
            } else {
                setFx(0, 0, 0);
                for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (short) 0);
            }

            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm != null) {
                nm.notify(NOTIF_ID, buildNotification("Background Audio Active: " + mode.toUpperCase()));
            }
        } catch (Throwable ignored) {
        }
    }

    private void setFx(int bass, int virt, int gainMb) {
        try {
            if (bassBoost != null) bassBoost.setStrength((short) bass);
            if (virtualizer != null) virtualizer.setStrength((short) virt);
            if (loudness != null) loudness.setTargetGain(gainMb);
        } catch (Throwable ignored) {
        }
    }

    private void createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel ch = new NotificationChannel(
                CHANNEL_ID, "MindBlowing Background Audio", NotificationManager.IMPORTANCE_LOW
            );
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm != null) nm.createNotificationChannel(ch);
        }
    }

    private Notification buildNotification(String text) {
        Intent openIntent = new Intent(this, MainActivity.class);
        PendingIntent openPi = PendingIntent.getActivity(this, 0, openIntent, PendingIntent.FLAG_IMMUTABLE);

        Intent stopIntent = new Intent(this, MindBlowingAudioService.class);
        stopIntent.setAction(ACTION_STOP);
        PendingIntent stopPi = PendingIntent.getService(this, 1, stopIntent, PendingIntent.FLAG_IMMUTABLE);

        Notification.Builder b = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
            ? new Notification.Builder(this, CHANNEL_ID)
            : new Notification.Builder(this);

        return b.setContentTitle("MindBlowing Studio")
            .setContentText(text)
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
        if (equalizer != null) equalizer.release();
        if (bassBoost != null) bassBoost.release();
        if (virtualizer != null) virtualizer.release();
        if (loudness != null) loudness.release();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
