package com.mindblowing.studio;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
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

public class MainActivity extends Activity {
    private WebView webView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        if (Build.VERSION.SDK_INT >= 33) {
            if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 100);
            }
        }

        startAudioService("woofer200", null, 160);

        webView = new WebView(this);
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        webView.addJavascriptInterface(new AudioFXBridge(), "AndroidAudioFX");
        webView.setWebViewClient(new WebViewClient());
        setContentView(webView);
        webView.loadUrl("file:///android_asset/index.html");
    }

    private void startAudioService(String audioMode, String videoMode, Integer boostPct) {
        Intent svc = new Intent(this, MindBlowingAudioService.class);
        svc.setAction(MindBlowingAudioService.ACTION_APPLY_MODE);
        if (audioMode != null) svc.putExtra(MindBlowingAudioService.EXTRA_MODE, audioMode);
        if (videoMode != null) svc.putExtra(MindBlowingAudioService.EXTRA_VIDEO, videoMode);
        if (boostPct != null) svc.putExtra(MindBlowingAudioService.EXTRA_BOOST, boostPct);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(svc);
        } else {
            startService(svc);
        }
    }

    public class AudioFXBridge {
        @JavascriptInterface
        public String applyPreset(String mode) {
            startAudioService(mode, null, null);
            return "Audio: " + mode.toUpperCase() + " (" + MindBlowingAudioService.getBoostPercent() + "%) | Video: " + MindBlowingAudioService.getActiveVideo().toUpperCase();
        }

        @JavascriptInterface
        public String setBoostPercent(int pct) {
            startAudioService(null, null, pct);
            return "Volume & Woofer Boost: " + pct + "% (Anti-Clipping Limiter Active)";
        }

        @JavascriptInterface
        public String applyVideoMode(String video) {
            if (!"normal".equals(video) && Build.VERSION.SDK_INT >= 23 && !Settings.canDrawOverlays(MainActivity.this)) {
                runOnUiThread(() -> {
                    Toast.makeText(MainActivity.this, "Allow 'Display over other apps' for system-wide video modes", Toast.LENGTH_LONG).show();
                    Intent i = new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:" + getPackageName()));
                    startActivity(i);
                });
                return "Grant 'Display over other apps' permission, then tap Video Mode again.";
            }
            startAudioService(null, video, null);
            return "Audio: " + MindBlowingAudioService.getActiveMode().toUpperCase() + " (" + MindBlowingAudioService.getBoostPercent() + "%) | Video: " + video.toUpperCase();
        }

        @JavascriptInterface
        public String stopEngine() {
            stopService(new Intent(MainActivity.this, MindBlowingAudioService.class));
            return "Background Audio & Video Engine stopped.";
        }

        @JavascriptInterface
        public void openExternalUrl(String url) {
            runOnUiThread(() -> {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
                } catch (Throwable t) {
                    Toast.makeText(MainActivity.this, "Cannot open URL", Toast.LENGTH_SHORT).show();
                }
            });
        }
    }
}
