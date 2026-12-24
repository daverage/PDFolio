package com.daverage.pdfolio;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.function.BooleanSupplier;
import java.util.function.LongConsumer;

/** Fetching a file and checking it is the one expected, for updates and recognition languages. */
final class Download {
    static HttpURLConnection open(String address, String agent) throws IOException {
        HttpURLConnection connection = (HttpURLConnection) new URL(address).openConnection();
        connection.setRequestProperty("User-Agent", agent);
        connection.setConnectTimeout(15000);
        connection.setReadTimeout(30000);
        if (connection.getResponseCode() != 200) throw new IOException("HTTP " + connection.getResponseCode());
        return connection;
    }

    /**
     * Writes the stream to the target, which is left behind only if it has the expected SHA-256 and
     * is no longer than the limit. Returns false, keeping nothing, if cancelled.
     */
    static boolean verified(InputStream in, File target, String sha256, long limit, BooleanSupplier cancelled,
                            LongConsumer received) throws IOException {
        boolean keep = false;
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            try (OutputStream out = new FileOutputStream(target)) {
                byte[] buffer = new byte[65536];
                long total = 0;
                int n;
                while ((n = in.read(buffer)) != -1) {
                    if (cancelled.getAsBoolean()) return false;
                    total += n;
                    if (total > limit) throw new IOException("Unexpected size");
                    out.write(buffer, 0, n);
                    digest.update(buffer, 0, n);
                    received.accept(total);
                }
            }
            StringBuilder hex = new StringBuilder();
            for (byte b : digest.digest()) hex.append(String.format("%02x", b & 255));
            if (!hex.toString().equals(sha256)) throw new IOException("Checksum mismatch");
            keep = true;
            return true;
        } catch (NoSuchAlgorithmException e) {
            throw new IOException(e);
        } finally {
            if (!keep) target.delete();
        }
    }
}
