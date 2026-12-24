package com.daverage.pdfolio;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Bundle;

import java.io.File;
import java.io.FileOutputStream;
import java.util.List;

/** Small on-device check using only the Android instrumentation API. */
public final class DeviceCheck extends Instrumentation {
    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        start();
    }

    @Override public void onStart() {
        Bundle result = new Bundle();
        try {
            Activity activity = startActivitySync(new Intent(getTargetContext(), MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            waitForIdleSync();
            if (activity == null || activity.isFinishing()) throw new AssertionError("Activity failed to start");
            File dir = getTargetContext().getCacheDir();
            File photo = new File(dir, "example.png");
            File pdf = new File(dir, "example.pdf");
            File export = new File(dir, "export.pdf");
            Bitmap picture = Bitmap.createBitmap(180, 320, Bitmap.Config.ARGB_8888);
            picture.eraseColor(0xff148178);
            try (FileOutputStream out = new FileOutputStream(photo)) {
                picture.compress(Bitmap.CompressFormat.PNG, 100, out);
            }
            BitmapFactory.Options opts = new BitmapFactory.Options();
            opts.inJustDecodeBounds = true;
            BitmapFactory.decodeFile(photo.getPath(), opts);
            FilesIO.photoPdf(photo, pdf, opts);
            List<Book.Page> pages = PdfPages.inspect(pdf, "sample");
            if (pages.size() != 1) throw new AssertionError("Image import");
            pages.set(0, pages.get(0).rotated());
            PdfPages.export(pages, export);
            Bitmap image = FilesIO.render(PdfPages.inspect(export, "copy").get(0), 360);
            if (image.getWidth() <= image.getHeight() || image.getPixel(80,80) == 0xffffffff) {
                throw new AssertionError("Missing image or incorrect rotation");
            }
            // Scan straightening, smaller export, signing, blank pages and passwords on real Android.
            Bitmap noise = Bitmap.createBitmap(2400, 2400, Bitmap.Config.ARGB_8888);
            int[] pixels = new int[2400 * 2400];
            java.util.Random random = new java.util.Random(1);
            for (int i = 0; i < pixels.length; i++) pixels[i] = 0xff000000 | random.nextInt(0xffffff);
            noise.setPixels(pixels, 0, 2400, 0, 0, 2400, 2400);
            Bitmap flat = FilesIO.straighten(noise, new float[]{100, 50, 2300, 120, 2250, 2350, 60, 2300});
            if (flat.getWidth() < 2000 || flat.getHeight() < 2000) throw new AssertionError("Straighten");
            File scan = new File(dir, "scan.pdf");
            FilesIO.bitmapPdf(flat, scan);
            File small = new File(dir, "small.pdf");
            PdfPages.export(PdfPages.inspect(scan, "scan"), small, true, "");
            if (small.length() >= scan.length()) throw new AssertionError("Smaller file is not smaller");
            File blank = new File(dir, "blank.pdf");
            PdfPages.blank(blank, 300, 400);
            Bitmap ink = Bitmap.createBitmap(100, 40, Bitmap.Config.ARGB_8888);
            ink.eraseColor(0xff000000);
            File signed = new File(dir, "signed.pdf");
            PdfPages.sign(PdfPages.inspect(blank, "blank").get(0).rotated(), ink, .1f, .1f, .3f, .2f, signed);
            Bitmap stamped = FilesIO.render(PdfPages.inspect(signed, "signed").get(0), 400);
            if (stamped.getWidth() != 400 || stamped.getPixel(100, 60) != 0xff000000
                    || stamped.getPixel(300, 240) != 0xffffffff) throw new AssertionError("Signature position");
            File secret = new File(dir, "secret.pdf");
            File opened = new File(dir, "opened.pdf");
            PdfPages.export(PdfPages.inspect(signed, "signed"), secret, false, "pa55");
            PdfPages.unlock(secret, "pa55", opened);
            FilesIO.render(PdfPages.inspect(opened, "opened").get(0), 100);
            tools(dir);
            for (File file : new File[]{scan, small, blank, signed, secret, opened}) file.delete();
            photo.delete();
            pdf.delete();
            export.delete();
            result.putString("stream", "PDFOLIO_DEVICE_OK\n");
            finish(Activity.RESULT_OK, result);
        } catch (Throwable failure) {
            result.putString("stream", android.util.Log.getStackTraceString(failure));
            finish(Activity.RESULT_CANCELED, result);
        }
    }

    /** Cleanup, text recognition, redaction, text and picture extraction. */
    private void tools(File dir) throws Exception {
        Bitmap paper = Bitmap.createBitmap(1200, 1600, Bitmap.Config.ARGB_8888);
        paper.eraseColor(0xffcccccc);
        android.graphics.Paint ink = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        ink.setTextSize(72);
        android.graphics.Canvas canvas = new android.graphics.Canvas(paper);
        canvas.drawText("Invoice number seven", 100, 300, ink);
        canvas.drawText("Secret holiday plans", 100, 900, ink);
        File scan = new File(dir, "words.pdf");
        FilesIO.bitmapPdf(paper, scan);
        // A sideways page, so the text layer and boxes must follow rotation.
        Book.Page sideways = PdfPages.inspect(scan, "words").get(0).rotated();
        Book.Page upright = PdfPages.inspect(scan, "words").get(0);

        Bitmap cleaned = FilesIO.enhance(FilesIO.flatten(upright), true, true, false);
        if ((cleaned.getPixel(20, 20) & 255) < 245) throw new AssertionError("Shadows were not removed");

        File searchable = new File(dir, "searchable.pdf");
        try (Ocr ocr = new Ocr(getTargetContext(), Language.ENGLISH)) {
            Bitmap picture = FilesIO.flatten(upright);
            PdfPages.searchable(upright, ocr.words(picture), Ocr.font(getTargetContext()), searchable);
        }
        String text = Extract.text(searchable).get(0);
        if (!text.contains("Invoice number seven") || !text.contains("Secret holiday")) {
            throw new AssertionError("Recognition: " + text);
        }
        if (!Extract.text(scan).get(0).isEmpty()) throw new AssertionError("Picture page has text");

        // Recognising a turned page puts the words where they are seen.
        File turned = new File(dir, "turned.pdf");
        try (Ocr ocr = new Ocr(getTargetContext(), Language.ENGLISH)) {
            Bitmap picture = FilesIO.flatten(sideways);
            android.graphics.Matrix back = new android.graphics.Matrix();
            back.setRotate(-90);
            Bitmap level = Bitmap.createBitmap(picture, 0, 0, picture.getWidth(), picture.getHeight(), back, true);
            List<PdfPages.Word> words = new java.util.ArrayList<>();
            for (PdfPages.Word w : ocr.words(level)) {
                words.add(new PdfPages.Word(w.text, 1 - w.y - w.height, w.x, w.height, w.width));
            }
            PdfPages.searchable(sideways, words, Ocr.font(getTargetContext()), turned);
        }
        if (Extract.text(turned).get(0).isEmpty()) throw new AssertionError("No text on turned page");

        scripts(dir, upright);

        // Redaction leaves no text underneath and blacks out the area.
        Bitmap flat = FilesIO.flatten(PdfPages.inspect(searchable, "s").get(0));
        new android.graphics.Canvas(flat).drawRect(0, flat.getHeight() * .5f, flat.getWidth(), flat.getHeight() * .6f, ink);
        File redacted = new File(dir, "redacted.pdf");
        float[] size = PdfPages.size(upright);
        FilesIO.bitmapPdf(flat, redacted, size[0], size[1]);
        if (!Extract.text(redacted).get(0).isEmpty()) throw new AssertionError("Redacted page kept text");
        float[] after = PdfPages.size(PdfPages.inspect(redacted, "r").get(0));
        if (Math.abs(after[0] - size[0]) > 1 || Math.abs(after[1] - size[1]) > 1) {
            throw new AssertionError("Redaction changed the page size");
        }

        File pictures = new File(dir, "pictures");
        pictures.mkdirs();
        List<File> found = Extract.pictures(scan, pictures);
        if (found.size() != 1 || !found.get(0).getName().endsWith(".jpg")) throw new AssertionError("Pictures");
        Bitmap back = BitmapFactory.decodeFile(found.get(0).getPath());
        if (back.getWidth() != 1200 || back.getHeight() != 1600) throw new AssertionError("Picture size");
        found.get(0).delete();
        for (File file : new File[]{scan, searchable, turned, redacted, pictures}) file.delete();
    }

    /** The text layer holds any script, not only what a built-in font can write. */
    private void scripts(File dir, Book.Page page) throws Exception {
        String[] samples = {"Zażółć", "Ελληνικά", "Привет", "中文测试", "Straße"};
        List<PdfPages.Word> words = new java.util.ArrayList<>();
        for (int i = 0; i < samples.length; i++) {
            words.add(new PdfPages.Word(samples[i], .1f, .1f + i * .1f, .4f, .04f));
        }
        File out = new File(dir, "scripts.pdf");
        PdfPages.searchable(page, words, Ocr.font(getTargetContext()), out);
        String text = Extract.text(out).get(0);
        for (String sample : samples) {
            if (!text.contains(sample)) throw new AssertionError("Lost " + sample + " in: " + text);
        }
        // Left for checking with another PDF reader.
        out.renameTo(new File(getTargetContext().getFilesDir(), "scripts.pdf"));

        // A real download, verified, then used.
        Language polish = Language.of("pol");
        if (!polish.download(getTargetContext(), () -> false, percent -> { })) throw new AssertionError("Download");
        try (Ocr ocr = new Ocr(getTargetContext(), polish)) {
            if (ocr.words(FilesIO.flatten(page)).isEmpty()) throw new AssertionError("Polish recognition");
        }
        if (polish.download(getTargetContext(), () -> true, percent -> { })) throw new AssertionError("Cancel");
        polish.file(getTargetContext()).delete();
    }
}
