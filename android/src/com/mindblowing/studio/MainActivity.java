package com.mindblowing.studio;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.media.audiofx.BassBoost;
import android.media.audiofx.Equalizer;
import android.media.audiofx.Virtualizer;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

public class MainActivity extends Activity {
    private static final int FILE_CHOOSER_REQ = 1001;
    private static final int PERM_REQ = 1002;

    private WebView webView;
    private ValueCallback<Uri[]> filePathCallback;
    private Equalizer equalizer;
    private BassBoost bassBoost;
    private Virtualizer virtualizer;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        requestRuntimePermissions();
        initAudioEffects();

        webView = new WebView(this);
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setAllowFileAccess(true);
        ws.setAllowContentAccess(true);
        ws.setMediaPlaybackRequiresUserGesture(false);

        webView.addJavascriptInterface(new AudioFXBridge(), "AndroidAudioFX");
        webView.setWebViewClient(new WebViewClient());
        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(final PermissionRequest request) {
                runOnUiThread(() -> request.grant(request.getResources()));
            }

            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (filePathCallback != null) filePathCallback.onReceiveValue(null);
                filePathCallback = callback;
                Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                intent.addCategory(Intent.CATEGORY_OPENABLE);
                intent.setType("*/*");
                intent.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"video/*", "audio/*"});
                startActivityForResult(Intent.createChooser(intent, "Select Video or Audio"), FILE_CHOOSER_REQ);
                return true;
            }
        });

        setContentView(webView);
        webView.loadUrl("file:///android_asset/index.html");
    }

    private void requestRuntimePermissions() {
        if (Build.VERSION.SDK_INT >= 23) {
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, PERM_REQ);
            }
        }
    }

    private void initAudioEffects() {
        try {
            equalizer = new Equalizer(0, 0);
            equalizer.setEnabled(true);
            bassBoost = new BassBoost(0, 0);
            bassBoost.setEnabled(true);
            virtualizer = new Virtualizer(0, 0);
            virtualizer.setEnabled(true);
        } catch (Throwable ignored) {
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == FILE_CHOOSER_REQ && filePathCallback != null) {
            Uri[] results = (resultCode == RESULT_OK && data != null && data.getData() != null)
                ? new Uri[]{data.getData()}
                : null;
            filePathCallback.onReceiveValue(results);
            filePathCallback = null;
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        if (equalizer != null) equalizer.release();
        if (bassBoost != null) bassBoost.release();
        if (virtualizer != null) virtualizer.release();
        super.onDestroy();
    }

    public class AudioFXBridge {
        @JavascriptInterface
        public String applyPreset(String preset) {
            try {
                if (equalizer == null) initAudioEffects();
                short bands = equalizer != null ? equalizer.getNumberOfBands() : 0;
                short[] range = equalizer != null ? equalizer.getBandLevelRange() : new short[]{-1500, 1500};
                short max = range[1];

                if ("crystal".equals(preset)) {
                    if (bassBoost != null) bassBoost.setStrength((short) 450);
                    if (virtualizer != null) virtualizer.setStrength((short) 500);
                    for (short i = 0; i < bands; i++) {
                        short level = (i == 0 || i == bands - 1) ? (short) (max * 0.65) : (short) (max * 0.25);
                        equalizer.setBandLevel(i, level);
                    }
                    return "Applied Crystal EQ + Spatial";
                } else if ("bass".equals(preset)) {
                    if (bassBoost != null) bassBoost.setStrength((short) 850);
                    if (virtualizer != null) virtualizer.setStrength((short) 300);
                    for (short i = 0; i < bands; i++) {
                        short level = (i <= 1) ? (short) (max * 0.8) : (short) 0;
                        equalizer.setBandLevel(i, level);
                    }
                    return "Applied Heavy Bass Boost";
                } else if ("surround".equals(preset)) {
                    if (bassBoost != null) bassBoost.setStrength((short) 350);
                    if (virtualizer != null) virtualizer.setStrength((short) 900);
                    for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (short) (max * 0.2));
                    return "Applied 3D Virtual Surround";
                } else {
                    if (bassBoost != null) bassBoost.setStrength((short) 0);
                    if (virtualizer != null) virtualizer.setStrength((short) 0);
                    for (short i = 0; i < bands; i++) equalizer.setBandLevel(i, (short) 0);
                    return "Reset Audio FX to Flat";
                }
            } catch (Throwable t) {
                return "Audio FX unavailable on this device: " + t.getMessage();
            }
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
