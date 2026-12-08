package com.mindblowing.studio;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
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

        // Automatically start the global background audio service when app opens
        startAudioService("clear");

        webView = new WebView(this);
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        webView.addJavascriptInterface(new AudioFXBridge(), "AndroidAudioFX");
        webView.setWebViewClient(new WebViewClient());
        setContentView(webView);
        webView.loadUrl("file:///android_asset/index.html");
    }

    private void startAudioService(String mode) {
        Intent svc = new Intent(this, MindBlowingAudioService.class);
        svc.setAction(MindBlowingAudioService.ACTION_APPLY_MODE);
        svc.putExtra(MindBlowingAudioService.EXTRA_MODE, mode);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(svc);
        } else {
            startService(svc);
        }
    }

    public class AudioFXBridge {
        @JavascriptInterface
        public String applyPreset(String mode) {
            startAudioService(mode);
            return "Background Audio Active: " + mode.toUpperCase() + " (applies to YouTube, Chrome & all apps)";
        }

        @JavascriptInterface
        public String stopEngine() {
            Intent svc = new Intent(MainActivity.this, MindBlowingAudioService.class);
            stopService(svc);
            return "Background Audio Engine stopped.";
        }

        @JavascriptInterface
        public String getActiveMode() {
            return MindBlowingAudioService.isRunning() ? MindBlowingAudioService.getActiveMode() : "stopped";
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
