package com.mindblowing.studio;

import android.Manifest;
import android.accounts.AccountManager;
import android.webkit.CookieManager;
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
import android.media.AudioAttributes;
import android.media.MediaPlayer;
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
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.Iterator;
import java.util.List;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class MainActivity extends Activity {
    private static final int REQ_PICK_ACCOUNT = 303;
    private static final String YTXTUBE_PKG = "com.tensei.ytxtube";
    private WebView webView;
    private MediaPlayer adFreePlayer;
    private String pendingSharedUrl = null;
    private boolean pageReady = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        if (Build.VERSION.SDK_INT >= 33) {
            if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 100);
            }
        }

        // Start clean at 0% Master Boost & Flat/Bypass so original song quality is untouched
        startAudioService("flat", null, 0, null);

        webView = new WebView(this);
        webView.setFitsSystemWindows(true);
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        webView.addJavascriptInterface(new AudioFXBridge(), "AndroidAudioFX");
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView view, String url) {
                pageReady = true;
                if (pendingSharedUrl != null) {
                    String u = pendingSharedUrl;
                    pendingSharedUrl = null;
                    deliverSharedUrl(u);
                }
            }
        });
        setContentView(webView);
        webView.loadUrl("file:///android_asset/index.html");

        handleIncomingIntent(getIntent());
        checkAndInstallUpdate(true);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleIncomingIntent(intent);
    }

    private void handleIncomingIntent(Intent intent) {
        if (intent == null) return;
        String shared = null;
        if (Intent.ACTION_SEND.equals(intent.getAction())) {
            shared = intent.getStringExtra(Intent.EXTRA_TEXT);
        } else if (Intent.ACTION_VIEW.equals(intent.getAction()) && intent.getData() != null) {
            shared = intent.getData().toString();
        }
        if (shared != null && !shared.trim().isEmpty()) {
            Matcher m = Pattern.compile("https?://\\S+").matcher(shared);
            String url = m.find() ? m.group() : shared.trim();
            if (pageReady) deliverSharedUrl(url);
            else pendingSharedUrl = url;
        }
    }

    private void deliverSharedUrl(String url) {
        if (webView == null) return;
        String js = "window.onSharedPlaylistUrl && window.onSharedPlaylistUrl(" + JSONObject.quote(url) + ");";
        webView.post(() -> webView.evaluateJavascript(js, null));
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == REQ_PICK_ACCOUNT && resultCode == RESULT_OK && data != null) {
            String email = data.getStringExtra(AccountManager.KEY_ACCOUNT_NAME);
            if (email != null && !email.isEmpty() && webView != null) {
                String js = "window.onPhoneGmailPicked && window.onPhoneGmailPicked(" + JSONObject.quote(email) + ");";
                webView.post(() -> webView.evaluateJavascript(js, null));
            }
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    @Override
    protected void onDestroy() {
        releaseAdFreePlayer();
        super.onDestroy();
    }

    private void releaseAdFreePlayer() {
        if (adFreePlayer != null) {
            try {
                if (adFreePlayer.isPlaying()) adFreePlayer.stop();
                adFreePlayer.release();
            } catch (Throwable ignored) {}
            adFreePlayer = null;
        }
    }

    private void notifyAdFreeState(String state, String title, String detail) {
        if (webView == null) return;
        String js = "window.onAdFreeState && window.onAdFreeState("
            + JSONObject.quote(state) + ","
            + JSONObject.quote(title == null ? "" : title) + ","
            + JSONObject.quote(detail == null ? "" : detail) + ");";
        webView.post(() -> webView.evaluateJavascript(js, null));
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
            return pi.versionName != null ? pi.versionName : "3.0.0";
        } catch (Throwable t) {
            return "3.0.0";
        }
    }

    private void checkAndInstallUpdate(boolean silentIfUpToDate) {
        new Thread(() -> {
            try {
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
                .setContentText("Version v" + latestTag + " is ready — tap to update inside MindBlowing.")
                .setSmallIcon(R.drawable.ic_launcher)
                .setContentIntent(pi)
                .setAutoCancel(true)
                .build());
        } catch (Throwable ignored) {}
    }

    private void downloadAndInstallApk(String apkUrl) {
        if (Build.VERSION.SDK_INT >= 26 && !getPackageManager().canRequestPackageInstalls()) {
            Toast.makeText(this, "Allow 'Install unknown apps' for MindBlowing", Toast.LENGTH_LONG).show();
            startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getPackageName())));
            return;
        }
        ProgressDialog pd = new ProgressDialog(this);
        pd.setTitle("Updating MindBlowing");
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

    // --- YTXTube InnerTube HTTP & JSON helpers ---

    private JSONObject postInnerTube(String host, String endpoint, JSONObject body, String clientName, String clientVer, String clientId) throws Exception {
        String origin = "https://" + host;
        JSONObject payload = new JSONObject(body.toString());
        JSONObject client = new JSONObject()
            .put("clientName", clientName)
            .put("clientVersion", clientVer)
            .put("hl", "en")
            .put("gl", "US");
        if ("ANDROID_VR".equals(clientName)) {
            client.put("deviceMake", "Oculus").put("deviceModel", "Quest 3").put("androidSdkVersion", 32);
        } else if ("IOS".equals(clientName)) {
            client.put("deviceMake", "Apple").put("deviceModel", "iPhone16,2").put("osName", "iPhone").put("osVersion", "18.3.2.22D82");
        }
        payload.put("context", new JSONObject().put("client", client));

        HttpURLConnection conn = (HttpURLConnection) new URL(origin + "/youtubei/v1/" + endpoint + "?prettyPrint=false&hl=en&gl=US").openConnection();
        conn.setRequestMethod("POST");
        conn.setDoOutput(true);
        conn.setConnectTimeout(10000);
        conn.setReadTimeout(12000);
        conn.setRequestProperty("Content-Type", "application/json");
        conn.setRequestProperty("Origin", origin);
        conn.setRequestProperty("Referer", origin + "/");
        if ("IOS".equals(clientName)) {
            conn.setRequestProperty("User-Agent", "com.google.ios.youtube/" + clientVer + " (iPhone16,2; U; CPU iOS 18_3_2 like Mac OS X;)");
        } else if ("ANDROID_VR".equals(clientName)) {
            conn.setRequestProperty("User-Agent", "com.google.android.apps.youtube.vr.oculus/" + clientVer + " (Linux; U; Android 12L; eureka-user Build/SQ3A.220605.009.A1) gzip");
        } else {
            conn.setRequestProperty("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:140.0) Gecko/20100101 Firefox/140.0");
        }
        if (clientId != null) conn.setRequestProperty("X-YouTube-Client-Name", clientId);
        conn.setRequestProperty("X-YouTube-Client-Version", clientVer);

        try (OutputStream os = conn.getOutputStream()) {
            os.write(payload.toString().getBytes(StandardCharsets.UTF_8));
        }
        int code = conn.getResponseCode();
        InputStream is = code >= 200 && code < 300 ? conn.getInputStream() : conn.getErrorStream();
        StringBuilder sb = new StringBuilder();
        if (is != null) {
            try (BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8))) {
                String line;
                while ((line = br.readLine()) != null) sb.append(line);
            }
        }
        if (code < 200 || code >= 300) throw new Exception("HTTP " + code);
        return new JSONObject(sb.toString());
    }

    private String jsonText(JSONObject obj, String key) {
        if (obj == null) return "";
        Object raw = obj.opt(key);
        if (raw instanceof String) return (String) raw;
        if (raw instanceof JSONObject) {
            JSONObject jo = (JSONObject) raw;
            String st = jo.optString("simpleText", "");
            if (!st.isEmpty()) return st;
            String ct = jo.optString("content", "");
            if (!ct.isEmpty()) return ct;
            JSONArray runs = jo.optJSONArray("runs");
            if (runs != null) {
                StringBuilder sb = new StringBuilder();
                for (int i = 0; i < runs.length(); i++) {
                    JSONObject r = runs.optJSONObject(i);
                    if (r != null) sb.append(r.optString("text", ""));
                }
                return sb.toString();
            }
        }
        return "";
    }

    private void collectTracksRecursive(Object node, String email, String album, List<JSONObject> out, Set<String> seen) {
        if (node instanceof JSONObject) {
            JSONObject obj = (JSONObject) node;
            Iterator<String> keys = obj.keys();
            while (keys.hasNext()) {
                String k = keys.next();
                Object val = obj.opt(k);
                if (val instanceof JSONObject) {
                    JSONObject child = (JSONObject) val;
                    String vid = "";
                    String title = "";
                    String artist = "";
                    if ("musicResponsiveListItemRenderer".equals(k)) {
                        JSONObject pid = child.optJSONObject("playlistItemData");
                        if (pid != null) vid = pid.optString("videoId", "");
                        if (vid.isEmpty()) {
                            JSONObject ov = child.optJSONObject("overlay");
                            JSONObject mtr = ov != null ? ov.optJSONObject("musicItemThumbnailOverlayRenderer") : null;
                            JSONObject ct = mtr != null ? mtr.optJSONObject("content") : null;
                            JSONObject mpbr = ct != null ? ct.optJSONObject("musicPlayButtonRenderer") : null;
                            JSONObject pne = mpbr != null ? mpbr.optJSONObject("playNavigationEndpoint") : null;
                            JSONObject we = pne != null ? pne.optJSONObject("watchEndpoint") : null;
                            if (we != null) vid = we.optString("videoId", "");
                        }
                        JSONArray cols = child.optJSONArray("flexColumns");
                        if (cols != null && cols.length() > 0) {
                            JSONObject c0 = cols.optJSONObject(0);
                            title = jsonText(c0 != null ? c0.optJSONObject("musicResponsiveListItemFlexColumnRenderer") : null, "text");
                        }
                        if (cols != null && cols.length() > 1) {
                            JSONObject c1 = cols.optJSONObject(1);
                            artist = jsonText(c1 != null ? c1.optJSONObject("musicResponsiveListItemFlexColumnRenderer") : null, "text");
                        }
                    } else if ("musicTwoRowItemRenderer".equals(k)) {
                        JSONObject ep = child.optJSONObject("navigationEndpoint");
                        JSONObject we = ep != null ? ep.optJSONObject("watchEndpoint") : null;
                        if (we != null) vid = we.optString("videoId", "");
                        title = jsonText(child, "title");
                        artist = jsonText(child, "subtitle");
                    } else if ("playlistVideoRenderer".equals(k) || "videoRenderer".equals(k) || "compactVideoRenderer".equals(k) || "playlistPanelVideoRenderer".equals(k)) {
                        vid = child.optString("videoId", "");
                        title = jsonText(child, "title");
                        artist = jsonText(child, "shortBylineText");
                        if (artist.isEmpty()) artist = jsonText(child, "longBylineText");
                    }
                    if (vid.length() == 11 && seen.add(vid)) {
                        try {
                            out.add(new JSONObject()
                                .put("id", vid)
                                .put("email", email)
                                .put("album", album)
                                .put("title", title.isEmpty() ? vid : title)
                                .put("artist", artist));
                        } catch (Throwable ignored) {}
                    }
                    collectTracksRecursive(child, email, album, out, seen);
                } else if (val instanceof JSONArray) {
                    collectTracksRecursive(val, email, album, out, seen);
                }
            }
        } else if (node instanceof JSONArray) {
            JSONArray arr = (JSONArray) node;
            for (int i = 0; i < arr.length(); i++) {
                collectTracksRecursive(arr.opt(i), email, album, out, seen);
            }
        }
    }

    private String extractPlaylistId(String input) {
        if (input == null) return "";
        String s = input.trim();
        Matcher m = Pattern.compile("[?&]list=([A-Za-z0-9_-]+)").matcher(s);
        if (m.find()) return m.group(1);
        if (s.matches("(PL|OLAK|UU|RD|LL|LM|FL)[A-Za-z0-9_-]{4,}")) return s;
        return "";
    }

    private String resolveStreamUrl(String videoId) {
        String[][] clients = {
            {"ANDROID_VR", "1.60.19"},
            {"IOS", "20.10.4"}
        };
        for (String[] c : clients) {
            try {
                JSONObject resp = postInnerTube("www.youtube.com", "player", new JSONObject().put("videoId", videoId).put("contentCheckOk", true).put("racyCheckOk", true), c[0], c[1], null);
                JSONObject sd = resp.optJSONObject("streamingData");
                if (sd == null) continue;
                String bestAudioUrl = "";
                int bestBitrate = -1;
                JSONArray adaptive = sd.optJSONArray("adaptiveFormats");
                if (adaptive != null) {
                    for (int i = 0; i < adaptive.length(); i++) {
                        JSONObject f = adaptive.optJSONObject(i);
                        if (f == null) continue;
                        String mime = f.optString("mimeType", "");
                        String u = f.optString("url", "");
                        if (mime.startsWith("audio/") && !u.isEmpty()) {
                            int br = f.optInt("bitrate", 0);
                            if (mime.contains("audio/mp4")) br += 500000; // prefer m4a for MediaPlayer
                            if (br > bestBitrate) {
                                bestBitrate = br;
                                bestAudioUrl = u;
                            }
                        }
                    }
                }
                if (!bestAudioUrl.isEmpty()) return bestAudioUrl;
                JSONArray fmts = sd.optJSONArray("formats");
                if (fmts != null) {
                    for (int i = 0; i < fmts.length(); i++) {
                        JSONObject f = fmts.optJSONObject(i);
                        if (f != null && !f.optString("url", "").isEmpty()) return f.optString("url");
                    }
                }
            } catch (Throwable ignored) {}
        }
        return "";
    }

    public class AudioFXBridge {
        @JavascriptInterface
        public String applyPreset(String mode) {
            startAudioService(mode, null, null, null);
            return "Audio: " + mode.toUpperCase() + " (Master Boost +" + MindBlowingAudioService.getBoostPercent() + "%) | Video: " + MindBlowingAudioService.getActiveVideo().toUpperCase();
        }

        @JavascriptInterface
        public String setBoostPercent(int pct) {
            startAudioService(null, null, pct, null);
            return pct == 0
                ? "Master Boost: 0% (Pure Original Song Quality)"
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
            return "Audio: " + MindBlowingAudioService.getActiveMode().toUpperCase() + " (+" + MindBlowingAudioService.getBoostPercent() + "%) | Video: " + video.toUpperCase();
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
        public void syncAccountsAsync(String accountsJson) {
            new Thread(() -> {
                JSONArray allTracks = new JSONArray();
                JSONArray sections = new JSONArray();
                StringBuilder notes = new StringBuilder();
                try {
                    JSONArray accs = new JSONArray(accountsJson);
                    for (int i = 0; i < accs.length(); i++) {
                        JSONObject acc = accs.optJSONObject(i);
                        if (acc == null) continue;
                        String email = acc.optString("email", "");
                        String rawUrl = acc.optString("url", "").trim();
                        if (email.isEmpty()) continue;

                        List<JSONObject> accTracks = new ArrayList<>();
                        Set<String> seen = new HashSet<>();
                        String pid = extractPlaylistId(rawUrl);

                        if (!pid.isEmpty()) {
                            String albumName = "Playlist " + pid;
                            try {
                                JSONObject resp = postInnerTube("music.youtube.com", "browse", new JSONObject().put("browseId", "VL" + pid), "WEB_REMIX", "1.20250101.01.00", "67");
                                JSONObject hdr = resp.optJSONObject("header");
                                String t = jsonText(hdr != null ? hdr.optJSONObject("musicDetailHeaderRenderer") : null, "title");
                                if (!t.isEmpty()) albumName = t;
                                collectTracksRecursive(resp, email, albumName, accTracks, seen);
                            } catch (Throwable ignored) {}

                            if (accTracks.isEmpty()) {
                                try {
                                    JSONObject resp2 = postInnerTube("www.youtube.com", "browse", new JSONObject().put("browseId", "VL" + pid), "WEB", "2.20260901.00.00", "1");
                                    collectTracksRecursive(resp2, email, albumName, accTracks, seen);
                                } catch (Throwable ignored) {}
                            }
                            if (accTracks.isEmpty()) {
                                try {
                                    String xml = fetchPlaylistFeed(pid);
                                    Matcher tm = Pattern.compile("<feed[^>]*>.*?<title>([^<]+)</title>", Pattern.DOTALL).matcher(xml);
                                    if (tm.find()) albumName = tm.group(1);
                                    Matcher em = Pattern.compile("<entry>.*?<(?:yt:)?videoId>([^<]+)</(?:yt:)?videoId>.*?<title>([^<]+)</title>.*?</entry>", Pattern.DOTALL).matcher(xml);
                                    while (em.find()) {
                                        String vid = em.group(1).trim();
                                        String title = em.group(2).trim();
                                        if (seen.add(vid)) {
                                            accTracks.add(new JSONObject().put("id", vid).put("email", email).put("album", albumName).put("title", title).put("artist", ""));
                                        }
                                    }
                                } catch (Throwable ignored) {}
                            }
                            if (!accTracks.isEmpty()) {
                                JSONArray secItems = new JSONArray();
                                for (int k = 0; k < Math.min(20, accTracks.size()); k++) secItems.put(accTracks.get(k));
                                sections.put(new JSONObject().put("title", albumName + " (" + email + ")").put("email", email).put("items", secItems));
                            } else {
                                notes.append(email).append(": Playlist ").append(pid).append(" is private or empty (make Unlisted/Public or Share from YouTube). ");
                            }
                        } else if (!rawUrl.isEmpty()) {
                            String query = rawUrl.replaceFirst("^https?://[^/]+/", "").replaceFirst("^@", "");
                            try {
                                JSONObject resp = postInnerTube("music.youtube.com", "search", new JSONObject().put("query", query), "WEB_REMIX", "1.20250101.01.00", "67");
                                collectTracksRecursive(resp, email, "Search: " + query, accTracks, seen);
                                if (!accTracks.isEmpty()) {
                                    JSONArray secItems = new JSONArray();
                                    for (int k = 0; k < Math.min(20, accTracks.size()); k++) secItems.put(accTracks.get(k));
                                    sections.put(new JSONObject().put("title", "Music for " + query + " (" + email + ")").put("email", email).put("items", secItems));
                                }
                            } catch (Throwable ignored) {}
                        }

                        // Always also pull YTXTube Music Home sections when an account has no explicit playlist or to enrich dashboard
                        if (accTracks.isEmpty()) {
                            try {
                                JSONObject homeResp = postInnerTube("music.youtube.com", "browse", new JSONObject().put("browseId", "FEmusic_home"), "WEB_REMIX", "1.20250101.01.00", "67");
                                collectTracksRecursive(homeResp, email, "YouTube Music Quick Picks", accTracks, seen);
                                if (!accTracks.isEmpty()) {
                                    JSONArray secItems = new JSONArray();
                                    for (int k = 0; k < Math.min(20, accTracks.size()); k++) secItems.put(accTracks.get(k));
                                    sections.put(new JSONObject().put("title", "Music Quick Picks (" + email + ")").put("email", email).put("items", secItems));
                                }
                            } catch (Throwable e) {
                                notes.append(email).append(": ").append(e.getMessage()).append(" ");
                            }
                        }

                        for (JSONObject tr : accTracks) allTracks.put(tr);
                    }
                } catch (Throwable t) {
                    notes.append(t.getMessage());
                }

                try {
                    JSONObject res = new JSONObject()
                        .put("ok", true)
                        .put("tracks", allTracks)
                        .put("sections", sections)
                        .put("note", notes.toString().trim());
                    String js = "window.onMusicSyncResult && window.onMusicSyncResult(" + res.toString() + ");";
                    if (webView != null) webView.post(() -> webView.evaluateJavascript(js, null));
                } catch (Throwable ignored) {}
            }).start();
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
        public void playAdFreeAudio(String videoId, String title, String artist) {
            notifyAdFreeState("loading", title, "Resolving ad-free stream...");
            new Thread(() -> {
                String streamUrl = resolveStreamUrl(videoId);
                if (streamUrl.isEmpty()) {
                    notifyAdFreeState("error", title, "Stream unavailable — try Open in YTXTube.");
                    return;
                }
                runOnUiThread(() -> {
                    try {
                        releaseAdFreePlayer();
                        adFreePlayer = new MediaPlayer();
                        adFreePlayer.setAudioAttributes(new AudioAttributes.Builder()
                            .setUsage(AudioAttributes.USAGE_MEDIA)
                            .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                            .build());
                        adFreePlayer.setDataSource(streamUrl);
                        adFreePlayer.setOnPreparedListener(mp -> {
                            mp.start();
                            notifyAdFreeState("playing", title, artist);
                        });
                        adFreePlayer.setOnCompletionListener(mp -> notifyAdFreeState("ended", title, ""));
                        adFreePlayer.setOnErrorListener((mp, what, extra) -> {
                            notifyAdFreeState("error", title, "Playback error (" + what + ")");
                            return true;
                        });
                        adFreePlayer.prepareAsync();
                    } catch (Throwable t) {
                        notifyAdFreeState("error", title, t.getMessage());
                    }
                });
            }).start();
        }

        @JavascriptInterface
        public String toggleAdFreePause() {
            if (adFreePlayer == null) return "idle";
            try {
                if (adFreePlayer.isPlaying()) {
                    adFreePlayer.pause();
                    return "paused";
                } else {
                    adFreePlayer.start();
                    return "playing";
                }
            } catch (Throwable t) {
                return "error";
            }
        }

        @JavascriptInterface
        public void stopAdFreeAudio() {
            runOnUiThread(() -> {
                releaseAdFreePlayer();
                notifyAdFreeState("stopped", "", "");
            });
        }

        @JavascriptInterface
        public boolean isYtxTubeInstalled() {
            try {
                getPackageManager().getPackageInfo(YTXTUBE_PKG, 0);
                return true;
            } catch (Throwable t) {
                return false;
            }
        }

        @JavascriptInterface
        public void openInYtxTube(String url) {
            runOnUiThread(() -> {
                try {
                    Intent i = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
                    if (isYtxTubeInstalled()) i.setPackage(YTXTUBE_PKG);
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(i);
                } catch (Throwable t) {
                    Toast.makeText(MainActivity.this, "Could not open YTXTube: " + t.getMessage(), Toast.LENGTH_SHORT).show();
                }
            });
        }

        @JavascriptInterface
        public void fetchLanSyncBundleAsync(String serverUrl) {
            new Thread(() -> {
                try {
                    String base = serverUrl.trim().replaceAll("/+$", "");
                    if (!base.startsWith("http")) base = "http://" + base;
                    HttpURLConnection conn = (HttpURLConnection) new URL(base + "/api/sync-bundle").openConnection();
                    conn.setConnectTimeout(6000);
                    conn.setReadTimeout(8000);
                    BufferedReader br = new BufferedReader(new InputStreamReader(conn.getInputStream(), StandardCharsets.UTF_8));
                    StringBuilder sb = new StringBuilder();
                    String line;
                    while ((line = br.readLine()) != null) sb.append(line);
                    br.close();
                    String js = "window.onLanSyncResult && window.onLanSyncResult(" + sb.toString() + ");";
                    if (webView != null) webView.post(() -> webView.evaluateJavascript(js, null));
                } catch (Throwable t) {
                    try {
                        String err = new JSONObject().put("ok", false).put("error", t.getMessage()).toString();
                        String js = "window.onLanSyncResult && window.onLanSyncResult(" + err + ");";
                        if (webView != null) webView.post(() -> webView.evaluateJavascript(js, null));
                    } catch (Throwable ignored) {}
                }
            }).start();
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
            return "Sub-Bass: " + bassPct + "% | Clarity: " + midPct + "% | Sparkle: " + treblePct + "% (Master Boost +" + MindBlowingAudioService.getBoostPercent() + "%)";
        }

        @JavascriptInterface
        public void pickPhoneGmail() {
            runOnUiThread(() -> {
                try {
                    startYtxSignIn();
                } catch (Throwable t) {
                    Toast.makeText(MainActivity.this, "Sign-in unavailable: " + t.getMessage(), Toast.LENGTH_SHORT).show();
                }
            });
        }

        @JavascriptInterface
        public void startYtxSignIn() {
            runOnUiThread(() -> {
                try {
                    // Clear existing cookies to start fresh sign-in
                    CookieManager.getInstance().removeAllCookies(null);
                    CookieManager.getInstance().removeSessionCookies(null);
                    CookieManager.getInstance().flush();
                    try { android.webkit.WebStorage.getInstance().deleteAllData(); } catch (Throwable ignored) {}

                    // Load Google sign-in page with account selection prompt
                    String signInUrl = "https://accounts.google.com/ServiceLogin?service=youtube&hl=en&prompt=select_account" +
                        "&continue=https%3A%2F%2Fwww.youtube.com%2Fsignin%3Faction_handle_signin%3Dtrue%26app%3Dm%26hl%3Den%26next%3D%252F";

                    // Save original WebViewClient to restore after sign-in
                    final WebViewClient originalClient = webView.getWebViewClient();

                    webView.loadUrl(signInUrl);

                    // Set up WebViewClient to detect sign-in completion via cookies
                    webView.setWebViewClient(new WebViewClient() {
                        @Override
                        public void onPageFinished(WebView view, String url) {
                            // Check for sign-in completion cookies
                            String cookies = "";
                            try {
                                cookies = CookieManager.getInstance().getCookie("https://www.youtube.com") + ";"
                                    + CookieManager.getInstance().getCookie("https://m.youtube.com") + ";"
                                    + CookieManager.getInstance().getCookie("https://youtube.com") + ";"
                                    + CookieManager.getInstance().getCookie("https://accounts.google.com");
                            } catch (Throwable ignored) {}

                            if (cookies.contains("SAPISID") || cookies.contains("LOGIN_INFO")) {
                                // Sign-in successful - restore original WebViewClient first
                                webView.setWebViewClient(originalClient);
                                // Extract email from page
                                webView.evaluateJavascript(
                                    """(function(){ try { var m = document.body.innerText.match(/[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}/); return m ? m[0] : ''; } catch(e){ return ''; } })()"""
                                ) { jsEmail ->
                                    String email = jsEmail != null ? jsEmail.replace("\"", "").trim() : "";
                                    if (email.contains("@") && email.length > 5) {
                                        // Send picked email back to JavaScript in index.html
                                        String js = "window.onPhoneGmailPicked && window.onPhoneGmailPicked(" + JSONObject.quote(email) + ");";
                                        if (webView != null) webView.post(() -> webView.evaluateJavascript(js, null));
                                    }
                                };
                            }
                        }

                        @Override
                        public boolean shouldOverrideUrlLoading(WebView view, String url) {
                            // Allow navigation within the sign-in flow
                            return false;
                        }
                    });
                } catch (Throwable t) {
                    Toast.makeText(MainActivity.this, "Sign-in failed: " + t.getMessage(), Toast.LENGTH_SHORT).show();
                }
            });
        }

        @JavascriptInterface
        public String stopEngine() {
            releaseAdFreePlayer();
            stopService(new Intent(MainActivity.this, MindBlowingAudioService.class));
            return "Background Audio & Video Engine stopped. Original song quality active.";
        }
    }
}
