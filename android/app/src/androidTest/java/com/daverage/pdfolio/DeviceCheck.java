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
