package com.daverage.pdfolio;

import android.content.ContentResolver;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Matrix;
import android.graphics.pdf.PdfDocument;
import android.graphics.pdf.PdfRenderer;
import android.media.ExifInterface;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.List;

/** All reads, rendering and writing happen on worker threads. */
final class FilesIO {
    static void copy(InputStream input, OutputStream output) throws IOException {
        if (input == null || output == null) throw new IOException("The file provider is unavailable.");
        byte[] buf = new byte[65536];
        int n;
        while ((n = input.read(buf)) != -1) output.write(buf, 0, n);
    }

    static List<Book.Page> read(ContentResolver resolver, Uri uri, File dir) throws IOException {
        if (!"content".equals(uri.getScheme())) throw new IOException("Choose a document in Files.");
        String name = "Document";
        try (Cursor c = resolver.query(uri, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (c != null && c.moveToFirst() && !c.isNull(0)) name = c.getString(0);
        }
        File input = File.createTempFile("source", ".pdf", dir);
        boolean success = false;
        try {
            try (InputStream in = resolver.openInputStream(uri); OutputStream out = new FileOutputStream(input)) {
                copy(in, out);
            }
            BitmapFactory.Options bounds = new BitmapFactory.Options();
            bounds.inJustDecodeBounds = true;
            BitmapFactory.decodeFile(input.getPath(), bounds);
            if (bounds.outWidth > 0 && bounds.outHeight > 0) {
                File photo = input;
                input = File.createTempFile("photo", ".pdf", dir);
                try { photoPdf(photo, input, bounds); }
                finally { photo.delete(); }
            }
            List<Book.Page> result = PdfPages.inspect(input, name);
            success = true;
            return result;
        } finally {
            if (!success) input.delete();
        }
    }

    static void photoPdf(File file, File output, BitmapFactory.Options opts) throws IOException {
        opts.inJustDecodeBounds = false;
        opts.inSampleSize = 1;
        while (Math.max(opts.outWidth, opts.outHeight) / opts.inSampleSize > 3000) opts.inSampleSize *= 2;
        Bitmap bitmap = BitmapFactory.decodeFile(file.getPath(), opts);
        if (bitmap == null) throw new IOException("Unable to decode this picture.");
        int exif = 1;
        try {
            exif = new ExifInterface(file).getAttributeInt(ExifInterface.TAG_ORIENTATION, 1);
        } catch (IOException ignored) { /* Not every image format has EXIF. */ }
        Matrix transform = new Matrix();
        switch (exif) {
            case 2: transform.setScale(-1, 1); break;
            case 3: transform.setRotate(180); break;
            case 4: transform.setScale(1, -1); break;
            case 5: transform.setRotate(90); transform.postScale(-1, 1); break;
            case 6: transform.setRotate(90); break;
            case 7: transform.setRotate(270); transform.postScale(-1, 1); break;
            case 8: transform.setRotate(270); break;
        }
        android.graphics.RectF bounds = new android.graphics.RectF(0, 0, bitmap.getWidth(), bitmap.getHeight());
        transform.mapRect(bounds);
        transform.postTranslate(-bounds.left, -bounds.top);
        float scale = 842f / Math.max(bounds.width(), bounds.height());
        transform.postScale(scale, scale);
        PdfDocument.PageInfo info = new PdfDocument.PageInfo.Builder(
            Math.max(1, Math.round(bounds.width() * scale)),
            Math.max(1, Math.round(bounds.height() * scale)), 1).create();
        PdfDocument pdf = new PdfDocument(); try (FileOutputStream out = new FileOutputStream(output)) {
            PdfDocument.Page page = pdf.startPage(info);
            Canvas canvas = page.getCanvas();
            canvas.drawColor(Color.WHITE);
            canvas.drawBitmap(bitmap, transform, null);
            pdf.finishPage(page);
            pdf.writeTo(out);
        } finally {
            pdf.close(); bitmap.recycle();
        }
    }

    static Bitmap render(Book.Page entry, int side) throws IOException {
        try (ParcelFileDescriptor fd = ParcelFileDescriptor.open(entry.file, ParcelFileDescriptor.MODE_READ_ONLY);
             PdfRenderer pdf = new PdfRenderer(fd);
             PdfRenderer.Page page = pdf.openPage(entry.index)) {
            float scale = side / (float) Math.max(page.getWidth(), page.getHeight());
            Bitmap image = Bitmap.createBitmap(Math.max(1, Math.round(page.getWidth() * scale)),
                Math.max(1, Math.round(page.getHeight() * scale)), Bitmap.Config.ARGB_8888);
            image.eraseColor(Color.WHITE);
            page.render(image, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY);
            if (entry.angle == 0) return image;
            Matrix rotate = new Matrix();
            rotate.setRotate(entry.angle);
            Bitmap turned = Bitmap.createBitmap(image, 0, 0, image.getWidth(), image.getHeight(), rotate, true);
            image.recycle();
            return turned;
        }
    }

    static void save(ContentResolver resolver, File file, Uri uri) throws IOException {
        try (InputStream in = new FileInputStream(file); OutputStream out = resolver.openOutputStream(uri, "wt")) {
            copy(in, out);
        }
    }
}
