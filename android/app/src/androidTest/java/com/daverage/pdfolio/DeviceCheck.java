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
}
