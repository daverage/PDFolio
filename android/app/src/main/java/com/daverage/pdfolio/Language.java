package com.daverage.pdfolio;

import android.content.Context;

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
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.function.BooleanSupplier;
import java.util.function.IntConsumer;

/** A text recognition language. English ships in the app; the rest are downloaded when asked for. */
final class Language {
    /** Pinned, so a download is either exactly the file listed here or is thrown away. */
    static final String SOURCE =
        "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/";

    static final Language ENGLISH = new Language("eng", "English", 0, "");

    static final List<Language> DOWNLOADABLE = Collections.unmodifiableList(Arrays.asList(
        new Language("ara", "Arabic", 1432056,
            "e3206d3dc87fd50c24a0fb9f01838615911d25168f4e64415244b67d2bb3e729"),
        new Language("chi_sim", "Chinese (simplified)", 2469156,
            "a5fcb6f0db1e1d6d8522f39db4e848f05984669172e584e8d76b6b3141e1f730"),
        new Language("chi_tra", "Chinese (traditional)", 2366642,
            "529c5b5797d64b126065cd55f2bb4c7fd7b15790798091b1ff259941a829330b"),
        new Language("ces", "Czech", 3795684,
            "934bcaf97ef3348413263331131c9fa7f55f30db333c711929c124fb635f7e1b"),
        new Language("dan", "Danish", 2580059,
            "acb1fd074487a31d1294fcdfd7d7c673467ffd8aeacb2ccd61ebcbf04eb4e2fa"),
        new Language("nld", "Dutch", 6050296,
            "ced0e5e046a84c908a6aa7accbef9a232c4a5d9a8276691b81c6ee64d02963f6"),
        new Language("fin", "Finnish", 7865732,
            "61a04cd62b507c3d9ae0e1cda399e6715ebf49dea9df47897c8acdcd3bd3e13c"),
        new Language("fra", "French", 1130365,
            "ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca"),
        new Language("deu", "German", 1525436,
            "19d219bbb6672c869d20a9636c6816a81eb9a71796cb93ebe0cb1530e2cdb22d"),
        new Language("ell", "Greek", 1419514,
            "4fba8a0b461038d51f1c20d043d4f2ac38c4e778f1b90830847f7bd8fa3ba726"),
        new Language("heb", "Hebrew", 961404,
            "11f9e43ab227f786352a50f75c94c2e9906f1baba86d93276da19da7ce0904db"),
        new Language("hin", "Hindi", 1122751,
            "4c73ffc59d497c186b19d1e90f5d721d678ea6b2e277b719bee4e2af12271825"),
        new Language("hun", "Hungarian", 5296273,
            "35067e7cfe102dcdc953f9a758fdfaa6296b17a1ee6d874ee780fa306430b9fb"),
        new Language("ita", "Italian", 2701314,
            "b8f89e1e785118dac4d51ae042c029a64edb5c3ee42ef73027a6d412748d8827"),
        new Language("jpn", "Japanese", 2471260,
            "1f5de9236d2e85f5fdf4b3c500f2d4926f8d9449f28f5394472d9e8d83b91b4d"),
        new Language("kor", "Korean", 1677415,
            "6b85e11d9bbf07863b97b3523b1b112844c43e713df8b66418a081fd1060b3b2"),
        new Language("nor", "Norwegian", 3610079,
            "0451eb4f8049ae78196806bf878a389a2f40f1386fe038568cf4441226ba6ef2"),
        new Language("pol", "Polish", 4765518,
            "c4476cdbc0e33d898d32345122b7be1cbf85ace15f920f06c7714756e1ef79b2"),
        new Language("por", "Portuguese", 1982756,
            "c4932b937207a9514b7514d518b931a99938c02a28a5a5a553f8599ed58b7deb"),
        new Language("ron", "Romanian", 2376323,
            "9adfde6b51ba4b97efd10ea37c3070fd3fc2bad7815e81f5c3c198cd96216cc9"),
        new Language("rus", "Russian", 3861738,
            "e16e5e036cce1d9ec2b00063cf8b54472625b9e14d893a169e2b0dedeb4df225"),
        new Language("spa", "Spanish", 2294433,
            "6f2e04d02774a18f01bed44b1111f2cd7f3ba7ac9dc4373cd3f898a40ea6b464"),
        new Language("swe", "Swedish", 4167034,
            "f7304988d41f833efebcc2d529df54b1903ecebbc3da1faabd19a0fddd4fe586"),
        new Language("tur", "Turkish", 4550554,
            "7393381111e1152420fc4092cb44eef4237580d21b92bf30d7d221aad192c6b7"),
        new Language("ukr", "Ukrainian", 3825102,
            "d59e53e2bded32f4445f124b4b00240fcac7e8044c003ab822ccb94f0b3db59b"),
        new Language("vie", "Vietnamese", 531275,
            "79df64caf7bcfb2a27df5042ecb6121e196eada34da774956995747636d5bfa1")));

    final String code, name, sha256;
    final int bytes;

    private Language(String code, String name, int bytes, String sha256) {
        this.code = code;
        this.name = name;
        this.bytes = bytes;
        this.sha256 = sha256;
    }

    static Language of(String code) {
        for (Language language : DOWNLOADABLE) if (language.code.equals(code)) return language;
        return ENGLISH;
    }

    /** For example "4.8 MB". */
    String size() { return String.format(java.util.Locale.ROOT, "%.1f MB", bytes / 1e6); }

    /** The folder Tesseract is given; it looks for tessdata inside it. */
    static File root(Context context) { return new File(context.getNoBackupFilesDir(), "ocr"); }

    File file(Context context) { return new File(root(context), "tessdata/" + code + ".traineddata"); }

    boolean installed(Context context) { return this == ENGLISH || file(context).isFile(); }

    /** Fetches and verifies the data. Returns false, keeping nothing, if cancelled. */
    boolean download(Context context, BooleanSupplier cancelled, IntConsumer percent) throws IOException {
        File target = file(context);
        target.getParentFile().mkdirs();
        File part = new File(target.getPath() + ".part");
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            HttpURLConnection connection = (HttpURLConnection) new URL(SOURCE + code + ".traineddata").openConnection();
            connection.setRequestProperty("User-Agent", "PDFolio");
            connection.setConnectTimeout(15000);
            connection.setReadTimeout(30000);
            if (connection.getResponseCode() != 200) throw new IOException("HTTP " + connection.getResponseCode());
            try (InputStream in = connection.getInputStream(); OutputStream out = new FileOutputStream(part)) {
                byte[] buffer = new byte[65536];
                long total = 0;
                int n, shown = -1;
                while ((n = in.read(buffer)) != -1) {
                    if (cancelled.getAsBoolean()) return false;
                    total += n;
                    if (total > bytes) throw new IOException("Unexpected size");
                    out.write(buffer, 0, n);
                    digest.update(buffer, 0, n);
                    int now = (int) (total * 100 / bytes);
                    if (now / 5 != shown / 5) percent.accept(shown = now);
                }
            }
            StringBuilder hex = new StringBuilder();
            for (byte b : digest.digest()) hex.append(String.format("%02x", b & 255));
            if (!hex.toString().equals(sha256) || !part.renameTo(target)) throw new IOException("Checksum mismatch");
            return true;
        } catch (NoSuchAlgorithmException | IOException e) {
            throw new IOException("Couldn’t download " + name + ". Check your connection and free storage.", e);
        } finally {
            part.delete();
        }
    }
}
