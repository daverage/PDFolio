package com.daverage.pdfolio;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;

import com.tom_roush.pdfbox.cos.COSDictionary;
import com.tom_roush.pdfbox.cos.COSName;
import com.tom_roush.pdfbox.cos.COSStream;
import com.tom_roush.pdfbox.io.MemoryUsageSetting;
import com.tom_roush.pdfbox.multipdf.PDFCloneUtility;
import com.tom_roush.pdfbox.pdmodel.PDDocument;
import com.tom_roush.pdfbox.pdmodel.PDPage;
import com.tom_roush.pdfbox.pdmodel.PDPageContentStream;
import com.tom_roush.pdfbox.pdmodel.PDResources;
import com.tom_roush.pdfbox.pdmodel.common.PDRectangle;
import com.tom_roush.pdfbox.pdmodel.encryption.AccessPermission;
import com.tom_roush.pdfbox.pdmodel.encryption.InvalidPasswordException;
import com.tom_roush.pdfbox.pdmodel.encryption.StandardProtectionPolicy;
import com.tom_roush.pdfbox.pdmodel.graphics.PDXObject;
import com.tom_roush.pdfbox.pdmodel.graphics.image.JPEGFactory;
import com.tom_roush.pdfbox.pdmodel.graphics.image.LosslessFactory;
import com.tom_roush.pdfbox.pdmodel.graphics.image.PDImageXObject;
import com.tom_roush.pdfbox.util.Matrix;

import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.IdentityHashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/** Read a source at most once per export, even when its pages are interleaved. */
final class PdfPages {
    /** The file needs a password before it can be opened. */
    static final class Locked extends IOException {
        Locked(Throwable cause) { super("This PDF needs a password.", cause); }
    }

    private static final int SMALL_SIDE = 1600;

    private static MemoryUsageSetting scratch(File file) {
        return MemoryUsageSetting.setupMixed(8L * 1024 * 1024).setTempDir(file.getParentFile());
    }

    static List<Book.Page> inspect(File file, String name) throws IOException {
        List<Book.Page> pages = new ArrayList<>();
        try (PDDocument pdf = PDDocument.load(file, scratch(file))) {
            // Opens without a password but forbids rearranging: respect the author's restriction.
            if (pdf.isEncrypted() && !pdf.getCurrentAccessPermission().canAssembleDocument()) {
                throw new IOException("This PDF doesn’t allow its pages to be changed.");
            }
            checkForms(pdf);
            for (PDPage ignored : pdf.getPages()) pages.add(new Book.Page(file, name, pages.size(), 0));
        } catch (InvalidPasswordException e) {
            throw new Locked(e);
        }
        if (pages.isEmpty()) throw new IOException("This PDF contains no pages.");
        return pages;
    }

    private static void checkForms(PDDocument pdf) throws IOException {
        if (pdf.getDocumentCatalog().getCOSObject().containsKey(COSName.ACRO_FORM)) {
            throw new IOException("Form and signature PDFs aren’t supported. Use a flattened copy.");
        }
    }

    /** Writes an unlocked working copy. Throws Locked if the password is wrong. */
    static void unlock(File source, String password, File target) throws IOException {
        try (PDDocument pdf = PDDocument.load(source, password, scratch(target))) {
            checkForms(pdf);
            pdf.setAllSecurityToBeRemoved(true);
            pdf.save(target);
        } catch (InvalidPasswordException e) {
            throw new Locked(e);
        }
    }

    /** Writes an unencrypted copy of a file that opens without a password. False if it wasn't encrypted. */
    static boolean decrypt(File source, File target) throws IOException {
        try (PDDocument pdf = PDDocument.load(source, scratch(source))) {
            if (!pdf.isEncrypted()) return false;
            pdf.setAllSecurityToBeRemoved(true);
            pdf.save(target);
            return true;
        }
    }

    static void export(List<Book.Page> pages, File target) throws IOException {
        export(pages, target, false, "");
    }

    static void export(List<Book.Page> pages, File target, boolean smaller, String password) throws IOException {
        if (pages.isEmpty()) throw new IOException("Select at least one page.");
        Map<File, List<Integer>> positions = new LinkedHashMap<>();
        for (int i = 0; i < pages.size(); i++) {
            positions.computeIfAbsent(pages.get(i).file, key -> new ArrayList<>()).add(i);
        }
        try (PDDocument out = new PDDocument(scratch(target))) {
            PDPage[] ordered = new PDPage[pages.size()];
            for (Map.Entry<File, List<Integer>> source : positions.entrySet()) {
                try (PDDocument input = PDDocument.load(source.getKey(), scratch(target))) {
                    if (input.getVersion() > out.getVersion()) out.setVersion(input.getVersion());
                    PDFCloneUtility clone = new PDFCloneUtility(out);
                    for (int i : source.getValue()) {
                        Book.Page item = pages.get(i);
                        PDPage page = input.getPage(item.index);
                        // Copy page content and inherited drawing resources. Following Parent or
                        // annotation links could pull the rest of the source into an extract.
                        COSDictionary data = new COSDictionary();
                        data.setItem(COSName.TYPE, COSName.PAGE);
                        data.setItem(COSName.MEDIA_BOX, page.getMediaBox());
                        data.setItem(COSName.CROP_BOX, page.getCropBox());
                        if (page.getResources() != null) data.setItem(COSName.RESOURCES, page.getResources());
                        for (String name : new String[]{"Contents", "Group", "UserUnit", "BleedBox", "TrimBox", "ArtBox"}) {
                            COSName key = COSName.getPDFName(name);
                            if (page.getCOSObject().containsKey(key)) data.setItem(key, page.getCOSObject().getItem(key));
                        }
                        PDPage copy = new PDPage((COSDictionary) clone.cloneForNewDocument(data));
                        copy.setRotation((page.getRotation() + item.angle) % 360);
                        ordered[i] = copy;
                    }
                }
            }
            for (PDPage page : ordered) out.addPage(page);
            if (smaller) shrink(out);
            if (!password.isEmpty()) {
                StandardProtectionPolicy policy = new StandardProtectionPolicy(
                    UUID.randomUUID().toString(), password, new AccessPermission());
                policy.setEncryptionKeyLength(256);
                out.protect(policy);
            }
            out.save(target);
        }
        try (PDDocument check = PDDocument.load(target, password, scratch(target))) {
            if (check.getNumberOfPages() != pages.size()) throw new IOException("Page count changed during export.");
        }
    }

    /** Re-encodes large pictures as smaller JPEGs, only where that saves space. Text is untouched. */
    private static void shrink(PDDocument document) throws IOException {
        Map<COSStream, PDImageXObject> done = new IdentityHashMap<>();
        for (PDPage page : document.getPages()) {
            PDResources resources = page.getResources();
            if (resources == null) continue;
            for (COSName name : resources.getXObjectNames()) {
                PDXObject object = resources.getXObject(name);
                if (!(object instanceof PDImageXObject)) continue;
                PDImageXObject image = (PDImageXObject) object;
                COSStream stream = image.getCOSObject();
                // Masks carry transparency that JPEG cannot hold.
                if (image.isStencil() || stream.containsKey(COSName.SMASK) || stream.containsKey(COSName.MASK)) continue;
                PDImageXObject replacement = done.get(stream);
                if (replacement == null) {
                    replacement = smallerImage(document, image);
                    done.put(stream, replacement);
                }
                if (replacement != image) resources.put(name, replacement);
            }
        }
    }

    private static PDImageXObject smallerImage(PDDocument document, PDImageXObject image) throws IOException {
        int side = Math.max(image.getWidth(), image.getHeight());
        if (side < 600 || (long) image.getWidth() * image.getHeight() > 40_000_000L) return image;
        Bitmap full = image.getImage();
        float scale = Math.min(1f, SMALL_SIDE / (float) side);
        Bitmap small = Bitmap.createBitmap(Math.max(1, Math.round(full.getWidth() * scale)),
            Math.max(1, Math.round(full.getHeight() * scale)), Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(small);
        canvas.drawColor(Color.WHITE);
        canvas.drawBitmap(full, null, new android.graphics.Rect(0, 0, small.getWidth(), small.getHeight()),
            new android.graphics.Paint(android.graphics.Paint.FILTER_BITMAP_FLAG));
        small.setHasAlpha(false);
        PDImageXObject result = JPEGFactory.createFromImage(document, small, 0.65f);
        small.recycle();
        full.recycle();
        return result.getCOSObject().getLength() < image.getCOSObject().getLength() ? result : image;
    }

    static void blank(File target, float width, float height) throws IOException {
        try (PDDocument pdf = new PDDocument()) {
            pdf.addPage(new PDPage(new PDRectangle(width, height)));
            pdf.save(target);
        }
    }

    /** Displayed size of a page in points, after rotation. */
    static float[] size(Book.Page entry) throws IOException {
        try (PDDocument pdf = PDDocument.load(entry.file, scratch(entry.file))) {
            PDPage page = pdf.getPage(entry.index);
            PDRectangle box = page.getCropBox();
            boolean sideways = (page.getRotation() + entry.angle) % 180 != 0;
            return sideways ? new float[]{box.getHeight(), box.getWidth()} : new float[]{box.getWidth(), box.getHeight()};
        }
    }

    /**
     * Writes a one-page copy with a signature picture drawn on it. The box is given as fractions of
     * the displayed page. This is a visual mark, not a cryptographic signature.
     */
    static void sign(Book.Page entry, Bitmap signature, float x, float y, float width, float height,
                     File target) throws IOException {
        List<Book.Page> one = new ArrayList<>();
        one.add(entry);
        File temp = File.createTempFile("unsigned", ".pdf", target.getParentFile());
        try {
            export(one, temp);
            try (PDDocument pdf = PDDocument.load(temp, scratch(target))) {
                PDPage page = pdf.getPage(0);
                PDRectangle box = page.getCropBox();
                float[] m = Stamp.matrix(x, y, width, height, box.getLowerLeftX(), box.getLowerLeftY(),
                    box.getWidth(), box.getHeight(), page.getRotation());
                PDImageXObject image = LosslessFactory.createFromImage(pdf, signature);
                try (PDPageContentStream content = new PDPageContentStream(
                        pdf, page, PDPageContentStream.AppendMode.APPEND, true, true)) {
                    content.drawImage(image, new Matrix(m[0], m[1], m[2], m[3], m[4], m[5]));
                }
                pdf.save(target);
            }
        } finally {
            temp.delete();
        }
    }
}
