package com.daverage.pdfolio;

import android.content.ContentResolver;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.pdf.PdfRenderer;
import android.media.ExifInterface;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import com.tom_roush.pdfbox.pdmodel.PDDocument;
import com.tom_roush.pdfbox.pdmodel.PDPage;
import com.tom_roush.pdfbox.pdmodel.PDPageContentStream;
import com.tom_roush.pdfbox.pdmodel.common.PDRectangle;
import com.tom_roush.pdfbox.pdmodel.graphics.image.JPEGFactory;

import java.nio.file.Files;
import java.nio.charset.StandardCharsets;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.List;

/** All reads, rendering and writing happen on worker threads. */
final class FilesIO {
    /** A copied source that cannot be opened until the user supplies its password. */
    static final class NeedsPassword extends IOException {
        final File file;
        final String name;

        NeedsPassword(File file, String name) {
            super("This PDF needs a password.");
            this.file = file;
            this.name = name;
        }
    }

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
        boolean keep = false;
        try {
            try (InputStream in = resolver.openInputStream(uri); OutputStream out = new FileOutputStream(input)) {
                copy(in, out);
            }
            BitmapFactory.Options bounds = bounds(input);
            if (bounds.outWidth > 0 && bounds.outHeight > 0) {
                File photo = input;
                input = File.createTempFile("photo", ".pdf", dir);
                try { photoPdf(photo, input, bounds); }
                finally { photo.delete(); }
            } else if (TextPdf.accepts(resolver.getType(uri), name) && !isPdf(input)) {
                File text = input;
                input = File.createTempFile("text", ".pdf", dir);
                try {
                    if (text.length() > 2_000_000) throw new IOException("That text file is too long.");
                    TextPdf.write(TextPdf.decode(Files.readAllBytes(text.toPath())), input);
                } finally { text.delete(); }
            }
            List<Book.Page> result;
            try {
                result = PdfPages.inspect(input, name);
            } catch (PdfPages.Locked e) {
                keep = true;
                throw new NeedsPassword(input, name);
            }
            // The previewer cannot read encrypted files, even ones that need no password.
            File plain = File.createTempFile("source", ".pdf", dir);
            if (PdfPages.decrypt(input, plain)) {
                input.delete();
                input = plain;
                result = PdfPages.inspect(input, name);
            } else {
                plain.delete();
            }
            keep = true;
            return result;
        } finally {
            if (!keep) input.delete();
        }
    }

    private static boolean isPdf(File file) throws IOException {
        byte[] head = new byte[1024];
        try (InputStream in = new FileInputStream(file)) {
            int n = in.read(head);
            return n > 0 && new String(head, 0, n, StandardCharsets.ISO_8859_1).contains("%PDF-");
        }
    }

    private static BitmapFactory.Options bounds(File file) {
        BitmapFactory.Options bounds = new BitmapFactory.Options();
        bounds.inJustDecodeBounds = true;
        BitmapFactory.decodeFile(file.getPath(), bounds);
        return bounds;
    }

    /** Decodes a picture the right way up, sampled so neither side exceeds maxSide. */
    static Bitmap picture(File file, int maxSide) throws IOException {
        return picture(file, bounds(file), maxSide);
    }

    private static Bitmap picture(File file, BitmapFactory.Options opts, int maxSide) throws IOException {
        opts.inJustDecodeBounds = false;
        opts.inSampleSize = 1;
        while (Math.max(opts.outWidth, opts.outHeight) / opts.inSampleSize > maxSide) opts.inSampleSize *= 2;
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
            default: return bitmap;
        }
        Bitmap upright = Bitmap.createBitmap(bitmap, 0, 0, bitmap.getWidth(), bitmap.getHeight(), transform, true);
        if (upright != bitmap) bitmap.recycle();
        return upright;
    }

    static void photoPdf(File file, File output, BitmapFactory.Options opts) throws IOException {
        Bitmap bitmap = picture(file, opts, 3000);
        try { bitmapPdf(bitmap, output); }
        finally { bitmap.recycle(); }
    }

    /** One page, long side A4 length, holding the picture as a JPEG on white. */
    static void bitmapPdf(Bitmap bitmap, File output) throws IOException {
        float scale = 842f / Math.max(bitmap.getWidth(), bitmap.getHeight());
        bitmapPdf(bitmap, output, Math.max(1, Math.round(bitmap.getWidth() * scale)),
            Math.max(1, Math.round(bitmap.getHeight() * scale)));
    }

    /** One page of the given size in points. */
    static void bitmapPdf(Bitmap bitmap, File output, float width, float height) throws IOException {
        Bitmap flat = bitmap;
        if (bitmap.hasAlpha()) {
            flat = Bitmap.createBitmap(bitmap.getWidth(), bitmap.getHeight(), Bitmap.Config.ARGB_8888);
            Canvas canvas = new Canvas(flat);
            canvas.drawColor(Color.WHITE);
            canvas.drawBitmap(bitmap, 0, 0, null);
            // Otherwise the encoder adds a needless transparency mask.
            flat.setHasAlpha(false);
        }
        try (PDDocument pdf = new PDDocument()) {
            PDPage page = new PDPage(new PDRectangle(width, height));
            pdf.addPage(page);
            try (PDPageContentStream content = new PDPageContentStream(pdf, page)) {
                content.drawImage(JPEGFactory.createFromImage(pdf, flat, 0.9f), 0, 0, width, height);
            }
            pdf.save(output);
        } finally {
            if (flat != bitmap) flat.recycle();
        }
    }

    /**
     * Straightens the four-sided area of a photo into a rectangle.
     * Corners are x,y pairs: top left, top right, bottom right, bottom left.
     */
    static Bitmap straighten(Bitmap photo, float[] c) throws IOException {
        float width = Math.max(distance(c, 0, 1), distance(c, 3, 2));
        float height = Math.max(distance(c, 0, 3), distance(c, 1, 2));
        float scale = Math.min(1f, 3000f / Math.max(width, height));
        int w = Math.max(1, Math.round(width * scale)), h = Math.max(1, Math.round(height * scale));
        Matrix matrix = new Matrix();
        if (!matrix.setPolyToPoly(c, 0, new float[]{0, 0, w, 0, w, h, 0, h}, 0, 4)) {
            throw new IOException("Move the corners further apart.");
        }
        Bitmap result = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(result);
        canvas.drawColor(Color.WHITE);
        canvas.drawBitmap(photo, matrix, new Paint(Paint.FILTER_BITMAP_FLAG));
        return result;
    }

    private static float distance(float[] c, int a, int b) {
        return (float) Math.hypot(c[a * 2] - c[b * 2], c[a * 2 + 1] - c[b * 2 + 1]);
    }

    static Bitmap render(Book.Page entry, int side) throws IOException {
        return render(entry, side, false);
    }

    /** The page as seen, at 200 dpi, limited to what phone memory can hold. */
    static Bitmap flatten(Book.Page entry) throws IOException {
        return render(entry, 2600, true);
    }

    private static Bitmap render(Book.Page entry, int side, boolean printed) throws IOException {
        try (ParcelFileDescriptor fd = ParcelFileDescriptor.open(entry.file, ParcelFileDescriptor.MODE_READ_ONLY);
             PdfRenderer pdf = new PdfRenderer(fd);
             PdfRenderer.Page page = pdf.openPage(entry.index)) {
            // The renderer reports page sizes in points.
            int longest = Math.max(page.getWidth(), page.getHeight());
            if (printed) side = Math.min(side, Math.round(longest * 200 / 72f));
            float scale = side / (float) longest;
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

    /** Applies scan cleanup, returning a new bitmap and recycling the old one. */
    static Bitmap enhance(Bitmap picture, boolean shadows, boolean contrast, boolean mono) {
        int w = picture.getWidth(), h = picture.getHeight();
        int[] pixels = new int[w * h];
        picture.getPixels(pixels, 0, w, 0, 0, w, h);
        picture.recycle();
        Enhance.apply(pixels, w, h, shadows, contrast, mono);
        Bitmap result = Bitmap.createBitmap(pixels, w, h, Bitmap.Config.ARGB_8888);
        Bitmap opaque = result.copy(Bitmap.Config.ARGB_8888, true);
        opaque.setHasAlpha(false);
        result.recycle();
        return opaque;
    }

    static void save(ContentResolver resolver, File file, Uri uri) throws IOException {
        try (InputStream in = new FileInputStream(file); OutputStream out = resolver.openOutputStream(uri, "wt")) {
            copy(in, out);
        }
    }
}
