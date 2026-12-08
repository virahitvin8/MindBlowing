package com.mindblowing.studio;

import android.Manifest;
import android.accounts.AccountManager;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.ProgressDialog;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;

public class MainActivity extends Activity {
    private static final int REQ_PICK_ACCOUNT = 303;
    private WebView webView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        if (Build.VERSION.SDK_INT >= 33) {
            if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 100);
            }
        }

        startAudioService("clear", null, 0, null);

        webView = new WebView(this);
        webView.setFitsSystemWindows(true);
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        webView.addJavascriptInterface(new AudioFXBridge(), "AndroidAudioFX");
        webView.setWebViewClient(new WebViewClient());
        setContentView(webView);
        webView.loadUrl("file:///android_asset/index.html");

        // Auto-check GitHub for updates on launch & send notification if available
        checkAndInstallUpdate(true);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == REQ_PICK_ACCOUNT && resultCode == RESULT_OK && data != null) {
            String email = data.getStringExtra(AccountManager.KEY_ACCOUNT_NAME);
            if (email != null && !email.isEmpty() && webView != null) {
                String safe = email.replace("'", "");
                webView.post(() -> webView.evaluateJavascript("window.onPhoneGmailPicked && window.onPhoneGmailPicked('" + safe + "');", null));
            }
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    private void startAudioService(String audioMode, String videoMode, Integer boostPct, Boolean glowOn) {
        Intent svc = new Intent(this, MindBlowingAudioService.class);
        svc.setAction(MindBlowingAudioService.ACTION_APPLY_MODE);
        if (audioMode != null) svc.putExtra(MindBlowingAudioService.EXTRA_MODE, audioMode);
        if (videoMode != null) svc.putExtra(MindBlowingAudioService.EXTRA_VIDEO, videoMode);
        if (boostPct != null) svc.putExtra(MindBlowingAudioService.EXTRA_BOOST, boostPct);
        if (glowOn != null) svc.putExtra(MindBlowingAudioService.EXTRA_GLOW, glowOn);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(svc);
        } else {
            startService(svc);
        }
    }

    private String getCurrentVersionName() {
        try {
            PackageInfo pi = getPackageManager().getPackageInfo(getPackageName(), 0);
            return pi.versionName != null ? pi.versionName : "1.8.0";
        } catch (Throwable t) {
            return "1.8.0";
        }
    }

    private void checkAndInstallUpdate(boolean silentIfUpToDate) {
        new Thread(() -> {
            try {
                // Use raw.githubusercontent.com (no 60/hr GitHub API rate-limit)
                HttpURLConnection conn = (HttpURLConnection) new URL("https://raw.githubusercontent.com/virahitvin8/MindBlowing/main/VERSION").openConnection();
                conn.setRequestProperty("User-Agent", "MindBlowing-Android");
                conn.setConnectTimeout(8000);
                conn.setReadTimeout(8000);
                BufferedReader br = new BufferedReader(new InputStreamReader(conn.getInputStream()));
                String latestTag = br.readLine();
                br.close();
                latestTag = latestTag != null ? latestTag.trim().replaceFirst("^v", "") : "";

                String current = getCurrentVersionName();
                final String finalApkUrl = "https://github.com/virahitvin8/MindBlowing/releases/download/v" + latestTag + "/MindBlowing-Studio.apk";

                if (!latestTag.isEmpty() && !latestTag.equals(current)) {
                    sendUpdateNotification(latestTag);
                    final String tagShow = latestTag;
                    runOnUiThread(() -> new AlertDialog.Builder(MainActivity.this)
                        .setTitle("MindBlowing Update (v" + tagShow + ")")
                        .setMessage("New MindBlowing v" + tagShow + " is ready (includes latest YTXTube ad-free & audio updates). Install now?")
                        .setPositiveButton("Update Now", (d, w) -> downloadAndInstallApk(finalApkUrl))
                        .setNegativeButton("Later", null)
                        .show());
                } else if (!silentIfUpToDate) {
                    runOnUiThread(() -> new AlertDialog.Builder(MainActivity.this)
                        .setTitle("Up to Date")
                        .setMessage("You are already running MindBlowing v" + current + ".")
                        .setPositiveButton("OK", null)
                        .show());
                }
            } catch (Throwable t) {
                if (!silentIfUpToDate) {
                    runOnUiThread(() -> Toast.makeText(MainActivity.this, "Update check failed: " + t.getMessage(), Toast.LENGTH_SHORT).show());
                }
            }
        }).start();
    }

    private void sendUpdateNotification(String latestTag) {
        try {
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm == null) return;
            String chId = "mindblowing_updates";
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                nm.createNotificationChannel(new NotificationChannel(chId, "MindBlowing Updates", NotificationManager.IMPORTANCE_DEFAULT));
            }
            Intent openIntent = new Intent(this, MainActivity.class);
            PendingIntent pi = PendingIntent.getActivity(this, 202, openIntent, PendingIntent.FLAG_IMMUTABLE);
            Notification.Builder b = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                ? new Notification.Builder(this, chId)
                : new Notification.Builder(this);
            nm.notify(202, b.setContentTitle("MindBlowing Update Available")
                .setContentText("Version v" + latestTag + " is ready — tap to update inside the app.")
                .setSmallIcon(R.drawable.ic_launcher)
                .setContentIntent(pi)
                .setAutoCancel(true)
                .build());
        } catch (Throwable ignored) {}
    }

    private void downloadAndInstallApk(String apkUrl) {
        if (Build.VERSION.SDK_INT >= 26 && !getPackageManager().canRequestPackageInstalls()) {
            Toast.makeText(this, "Allow 'Install unknown apps' for MindBlowing Studio", Toast.LENGTH_LONG).show();
            startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getPackageName())));
            return;
        }
        ProgressDialog pd = new ProgressDialog(this);
        pd.setTitle("Updating MindBlowing Studio");
        pd.setMessage("Downloading APK...");
        pd.setCancelable(false);
        pd.show();

        new Thread(() -> {
            try {
                HttpURLConnection conn = (HttpURLConnection) new URL(apkUrl).openConnection();
                conn.setInstanceFollowRedirects(true);
                File outFile = new File(getCacheDir(), "update.apk");
                try (InputStream in = conn.getInputStream(); FileOutputStream out = new FileOutputStream(outFile)) {
                    byte[] buf = new byte[8192];
                    int n;
                    while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                }
                runOnUiThread(() -> {
                    pd.dismiss();
                    Uri apkUri = Uri.parse("content://com.mindblowing.studio.apkprovider/update.apk");
                    Intent install = new Intent(Intent.ACTION_VIEW);
                    install.setDataAndType(apkUri, "application/vnd.android.package-archive");
                    install.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(install);
                });
            } catch (Throwable t) {
                runOnUiThread(() -> {
                    pd.dismiss();
                    Toast.makeText(MainActivity.this, "Download failed: " + t.getMessage(), Toast.LENGTH_LONG).show();
                });
            }
        }).start();
    }

    public class AudioFXBridge {
        @JavascriptInterface
        public String applyPreset(String mode) {
            startAudioService(mode, null, null, null);
            return "Audio: " + mode.toUpperCase() + " (" + MindBlowingAudioService.getBoostPercent() + "%) | Video: " + MindBlowingAudioService.getActiveVideo().toUpperCase();
        }

        @JavascriptInterface
        public String setBoostPercent(int pct) {
            startAudioService(null, null, pct, null);
            return pct == 0
                ? "Volume Boost: 0% (Original Clean Quality)"
                : "Volume Boost: +" + pct + "% (Anti-Crackle Limiter Active)";
        }

        @JavascriptInterface
        public String applyVideoMode(String video) {
            if (!"normal".equals(video) && Build.VERSION.SDK_INT >= 23 && !Settings.canDrawOverlays(MainActivity.this)) {
                runOnUiThread(() -> {
                    Toast.makeText(MainActivity.this, "Allow 'Display over other apps' for system-wide video modes", Toast.LENGTH_LONG).show();
                    startActivity(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:" + getPackageName())));
                });
                return "Grant 'Display over other apps' permission, then tap Video Mode again.";
            }
            startAudioService(null, video, null, null);
            return "Audio: " + MindBlowingAudioService.getActiveMode().toUpperCase() + " (" + MindBlowingAudioService.getBoostPercent() + "%) | Video: " + video.toUpperCase();
        }

        @JavascriptInterface
        public String setGlowScreen(boolean enabled) {
            if (enabled && Build.VERSION.SDK_INT >= 23 && !Settings.canDrawOverlays(MainActivity.this)) {
                runOnUiThread(() -> {
                    Toast.makeText(MainActivity.this, "Allow 'Display over other apps' for Glow Screen border", Toast.LENGTH_LONG).show();
                    startActivity(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:" + getPackageName())));
                });
                return "Grant 'Display over other apps' permission, then toggle Glow Screen ON.";
            }
            if (enabled && Build.VERSION.SDK_INT >= 23 && checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                runOnUiThread(() -> requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 101));
            }
            startAudioService(null, null, null, enabled);
            return enabled ? "RGB / Full-Color Glow Screen ON (reacts to music across YouTube & all apps)" : "Glow Screen OFF";
        }

        @JavascriptInterface
        public void checkUpdatesInApp() {
            runOnUiThread(() -> checkAndInstallUpdate(false));
        }

        @JavascriptInterface
        public String fetchPlaylistFeed(String playlistId) {
            try {
                HttpURLConnection conn = (HttpURLConnection) new URL("https://www.youtube.com/feeds/videos.xml?playlist_id=" + Uri.encode(playlistId)).openConnection();
                conn.setRequestProperty("User-Agent", "MindBlowing-Android");
                conn.setConnectTimeout(8000);
                BufferedReader br = new BufferedReader(new InputStreamReader(conn.getInputStream()));
                StringBuilder sb = new StringBuilder();
                String line;
                while ((line = br.readLine()) != null) sb.append(line).append("\n");
                br.close();
                return sb.toString();
            } catch (Throwable t) {
                return "";
            }
        }

        @JavascriptInterface
        public String setCalibration(int bassPct, int midPct, int treblePct) {
            Intent svc = new Intent(MainActivity.this, MindBlowingAudioService.class);
            svc.setAction(MindBlowingAudioService.ACTION_APPLY_MODE);
            svc.putExtra(MindBlowingAudioService.EXTRA_CAL_BASS, bassPct);
            svc.putExtra(MindBlowingAudioService.EXTRA_CAL_MID, midPct);
            svc.putExtra(MindBlowingAudioService.EXTRA_CAL_TREBLE, treblePct);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) startForegroundService(svc);
            else startService(svc);
            return "Sub-Bass: " + bassPct + "% | Clarity: " + midPct + "% | Sparkle: " + treblePct + "%";
        }

        @JavascriptInterface
        public void pickPhoneGmail() {
            runOnUiThread(() -> {
                try {
                    Intent intent = AccountManager.newChooseAccountIntent(
                        null, null, new String[]{"com.google"}, null, null, null, null
                    );
                    startActivityForResult(intent, REQ_PICK_ACCOUNT);
                } catch (Throwable t) {
                    Toast.makeText(MainActivity.this, "Account picker unavailable: " + t.getMessage(), Toast.LENGTH_SHORT).show();
                }
            });
        }

        @JavascriptInterface
        public void openYtxMusic(String url) {
            runOnUiThread(() -> {
                AlertDialog.Builder b = new AlertDialog.Builder(MainActivity.this);
                WebView wv = new WebView(MainActivity.this);
                wv.getSettings().setJavaScriptEnabled(true);
                wv.getSettings().setDomStorageEnabled(true);
                wv.setWebViewClient(new WebViewClient());
                wv.loadUrl(url);
                b.setTitle("YTXTube Ad-Free Music").setView(wv).setPositiveButton("Close", null).show();
            });
        }

        @JavascriptInterface
        public String stopEngine() {
            stopService(new Intent(MainActivity.this, MindBlowingAudioService.class));
            return "Background Audio & Video Engine stopped.";
        }
    }
}
