package com.daverage.pdfolio;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Version and checksum rules for updates, kept free of Android classes so they can be tested. */
final class Release {
    static final String APK = "PDFolio-Android-preview.apk";
    static final String DOWNLOADS = "https://github.com/daverage/PDFolio/releases/download/";

    private static final Pattern VERSION = Pattern.compile("v?(\\d{1,4})\\.(\\d{1,4})\\.(\\d{1,4})");

    private static int[] parse(String version) {
        Matcher m = VERSION.matcher(version.trim());
        if (!m.matches()) return null;
        return new int[]{Integer.parseInt(m.group(1)), Integer.parseInt(m.group(2)), Integer.parseInt(m.group(3))};
    }

    static boolean newer(String candidate, String current) {
        int[] a = parse(candidate), b = parse(current);
        if (a == null || b == null) return false;
        for (int i = 0; i < 3; i++) if (a[i] != b[i]) return a[i] > b[i];
        return false;
    }

    /** The expected SHA-256 for a file in a SHA256SUMS listing, or null. */
    static String checksum(String sums, String name) {
        for (String line : sums.split("\n")) {
            String[] part = line.trim().split("\\s+");
            if (part.length == 2 && part[1].replace("*", "").equals(name)) {
                return part[0].toLowerCase(java.util.Locale.ROOT);
            }
        }
        return null;
    }
}
