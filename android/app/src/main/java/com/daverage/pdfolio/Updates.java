package com.daverage.pdfolio;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageInstaller;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

/**
 * Opt-out daily release check and user-requested install. This is the app's only network use, and it
 * sends nothing about the user or their documents. Android itself asks before anything is installed,
 * and refuses an APK signed with a different key.
 */
final class Updates {
    private static final String API = "https://api.github.com/repos/daverage/PDFolio/releases/latest";
    private static final String INSTALL = "com.daverage.pdfolio.INSTALL";

    private final Activity activity;
    private final SharedPreferences settings;
    private final Handler main = new Handler(Looper.getMainLooper());
    private boolean busy;

    private final BroadcastReceiver status = new BroadcastReceiver() {
        @SuppressWarnings("deprecation")
        @Override public void onReceive(Context context, Intent intent) {
            int code = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
            if (code == PackageInstaller.STATUS_PENDING_USER_ACTION) {
                Intent confirm = intent.getParcelableExtra(Intent.EXTRA_INTENT);
                if (confirm != null) activity.startActivity(confirm);
            } else if (code != PackageInstaller.STATUS_SUCCESS && code != PackageInstaller.STATUS_FAILURE_ABORTED) {
                new AlertDialog.Builder(activity).setTitle("Update not installed")
                    .setMessage("If this copy is an older preview, save your work, uninstall it and install the new APK "
                        + "from the PDFolio release page.")
                    .setPositiveButton("OK", null).show();
            }
        }
    };

    Updates(Activity activity) {
        this.activity = activity;
        settings = activity.getSharedPreferences("updates", Context.MODE_PRIVATE);
        IntentFilter filter = new IntentFilter(INSTALL);
        if (Build.VERSION.SDK_INT >= 33) activity.registerReceiver(status, filter, Context.RECEIVER_NOT_EXPORTED);
        else activity.registerReceiver(status, filter);
    }

    void close() { activity.unregisterReceiver(status); }

    boolean automatic() { return settings.getBoolean("automatic", true); }

    void automatic(boolean on) { settings.edit().putBoolean("automatic", on).apply(); }

    String version() {
        try {
            return activity.getPackageManager().getPackageInfo(activity.getPackageName(), 0).versionName;
        } catch (android.content.pm.PackageManager.NameNotFoundException e) {
            return "";
        }
    }

    /** Quiet unless there is something newer, and at most once a day. */
    void startup() {
        if (automatic() && System.currentTimeMillis() - settings.getLong("checked", 0) > 86_400_000L) check(false);
    }

    void check(boolean asked) {
        if (busy) return;
        busy = true;
        if (asked) say("Checking for updates…");
        new Thread(() -> {
            try {
                JSONObject release = new JSONObject(text(API));
                String version = release.getString("tag_name").replaceFirst("^v", "");
                String apk = null, sums = null;
                JSONArray assets = release.getJSONArray("assets");
                for (int i = 0; i < assets.length(); i++) {
                    JSONObject asset = assets.getJSONObject(i);
                    String url = asset.getString("browser_download_url");
                    if (!url.startsWith(Release.DOWNLOADS)) continue;
                    if (Release.APK.equals(asset.getString("name"))) apk = url;
                    if ("SHA256SUMS.txt".equals(asset.getString("name"))) sums = url;
                }
                settings.edit().putLong("checked", System.currentTimeMillis()).apply();
                String found = apk, listing = sums;
                finish(() -> {
                    if (found != null && listing != null && Release.newer(version, version())) {
                        offer(version, found, listing);
                    } else if (asked) {
                        say("PDFolio " + version() + " is up to date.");
                    }
                });
            } catch (IOException | JSONException e) {
                finish(() -> { if (asked) say("Couldn’t check for updates. Check your connection."); });
            }
        }).start();
    }

    private void offer(String version, String apk, String sums) {
        new AlertDialog.Builder(activity).setTitle("Update available")
            .setMessage("PDFolio " + version + " is available. You have " + version()
                + ".\n\nDownload and install it? Your pages are kept.")
            .setNegativeButton("Later", null)
            .setPositiveButton("Update", (dialog, which) -> install(apk, sums)).show();
    }

    private void install(String apk, String sums) {
        if (!activity.getPackageManager().canRequestPackageInstalls()) {
            say("Allow PDFolio to install updates, then choose Check for updates again.");
            activity.startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                Uri.parse("package:" + activity.getPackageName())));
            return;
        }
        if (busy) return;
        busy = true;
        say("Downloading the update…");
        new Thread(() -> {
            File file = new File(activity.getCacheDir(), "update.apk");
            try {
                String expected = Release.checksum(text(sums), Release.APK);
                try (InputStream in = open(apk).getInputStream(); OutputStream out = new FileOutputStream(file)) {
                    FilesIO.copy(in, out);
                }
                if (!sha256(file).equals(expected)) throw new IOException("Checksum mismatch");
                commit(file);
                finish(() -> { });
            } catch (IOException | RuntimeException e) {
                finish(() -> say("The update couldn’t be downloaded and verified. Nothing was changed."));
            } finally {
                file.delete();
            }
        }).start();
    }

    private void commit(File apk) throws IOException {
        PackageInstaller installer = activity.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams params =
            new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(activity.getPackageName());
        int id = installer.createSession(params);
        try (PackageInstaller.Session session = installer.openSession(id)) {
            try (InputStream in = new FileInputStream(apk);
                 OutputStream out = session.openWrite("pdfolio", 0, apk.length())) {
                FilesIO.copy(in, out);
                session.fsync(out);
            }
            // The system fills in the result, so this must be mutable; the package limits who receives it.
            int flags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
            session.commit(PendingIntent.getBroadcast(activity, id,
                new Intent(INSTALL).setPackage(activity.getPackageName()), flags).getIntentSender());
        }
    }

    private static HttpURLConnection open(String address) throws IOException {
        HttpURLConnection connection = (HttpURLConnection) new URL(address).openConnection();
        connection.setRequestProperty("User-Agent", "PDFolio-update-check");
        connection.setConnectTimeout(15000);
        connection.setReadTimeout(30000);
        if (connection.getResponseCode() != 200) throw new IOException("HTTP " + connection.getResponseCode());
        return connection;
    }

    private static String text(String address) throws IOException {
        try (InputStream in = open(address).getInputStream()) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            FilesIO.copy(in, out);
            return out.toString("UTF-8");
        }
    }

    private static String sha256(File file) throws IOException {
        try (InputStream in = new FileInputStream(file)) {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] buffer = new byte[65536];
            int n;
            while ((n = in.read(buffer)) != -1) digest.update(buffer, 0, n);
            StringBuilder hex = new StringBuilder();
            for (byte b : digest.digest()) hex.append(String.format("%02x", b & 0xff));
            return hex.toString();
        } catch (NoSuchAlgorithmException e) {
            throw new IOException(e);
        }
    }

    private void finish(Runnable action) {
        main.post(() -> {
            busy = false;
            if (!activity.isFinishing() && !activity.isDestroyed()) action.run();
        });
    }

    private void say(String text) {
        android.widget.Toast.makeText(activity, text, android.widget.Toast.LENGTH_LONG).show();
    }
}
