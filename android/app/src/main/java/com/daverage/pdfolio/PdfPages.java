package com.daverage.pdfolio;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;

import com.tom_roush.pdfbox.cos.COSArray;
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
import com.tom_roush.pdfbox.text.PDFTextStripper;
import com.tom_roush.pdfbox.util.Matrix;

import java.io.File;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.IdentityHashMap;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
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
                        ordered[i] = copy(clone, page, item.angle);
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

    /**
     * Copies page content and inherited drawing resources. Following Parent or annotation links
     * could pull the rest of the source into an extract.
     */
    private static PDPage copy(PDFCloneUtility clone, PDPage page, int angle) throws IOException {
        COSDictionary data = new COSDictionary();
        data.setItem(COSName.TYPE, COSName.PAGE);
        data.setItem(COSName.MEDIA_BOX, page.getMediaBox());
        data.setItem(COSName.CROP_BOX, page.getCropBox());
        if (page.getResources() != null) data.setItem(COSName.RESOURCES, page.getResources());
        for (String name : new String[]{"Contents", "Group", "UserUnit", "BleedBox", "TrimBox", "ArtBox"}) {
            COSName key = COSName.getPDFName(name);
            if (page.getCOSObject().containsKey(key)) data.setItem(key, page.getCOSObject().getItem(key));
        }
        PDPage result = new PDPage((COSDictionary) clone.cloneForNewDocument(data));
        result.setRotation((page.getRotation() + angle) % 360);
        return result;
    }

    private interface Edit { void apply(PDDocument pdf, PDPage page) throws IOException; }

    /** The source files a job reads, kept open so each is parsed once rather than once per page. */
    static final class Sources implements AutoCloseable {
        /** Enough for interleaved fronts and backs without holding every photo of a long scan open. */
        private static final int OPEN = 4;
        private final LinkedHashMap<File, PDDocument> open = new LinkedHashMap<>(8, .75f, true);

        private PDDocument get(File file) throws IOException {
            PDDocument pdf = open.get(file);
            if (pdf != null) return pdf;
            if (open.size() >= OPEN) {
                Iterator<PDDocument> eldest = open.values().iterator();
                eldest.next().close();
                eldest.remove();
            }
            pdf = PDDocument.load(file, scratch(file));
            open.put(file, pdf);
            return pdf;
        }

        /** Displayed size of a page in points, after rotation. */
        float[] size(Book.Page entry) throws IOException {
            PDPage page = get(entry.file).getPage(entry.index);
            PDRectangle box = page.getCropBox();
            boolean sideways = (page.getRotation() + entry.angle) % 180 != 0;
            return sideways ? new float[]{box.getHeight(), box.getWidth()} : new float[]{box.getWidth(), box.getHeight()};
        }

        boolean hasText(Book.Page entry) throws IOException {
            PDFTextStripper stripper = new PDFTextStripper();
            stripper.setStartPage(entry.index + 1);
            stripper.setEndPage(entry.index + 1);
            return !stripper.getText(get(entry.file)).trim().isEmpty();
        }

        /** Writes a one-page copy of the page with a change made to it. */
        private void edit(Book.Page entry, File target, Edit change) throws IOException {
            PDDocument input = get(entry.file);
            try (PDDocument out = new PDDocument(scratch(target))) {
                out.setVersion(Math.max(out.getVersion(), input.getVersion()));
                PDPage page = copy(new PDFCloneUtility(out), input.getPage(entry.index), entry.angle);
                out.addPage(page);
                change.apply(out, page);
                out.save(target);
            }
        }

        @Override public void close() throws IOException {
            for (PDDocument pdf : open.values()) pdf.close();
            open.clear();
        }

        /**
         * Writes a one-page copy with invisible text over the words, so the page can be searched.
         * The font is Tesseract's glyphless one: nothing is drawn, and each character code is its own
         * UTF-16 value, so any script can be searched and copied.
         */
        void searchable(Book.Page entry, List<Word> words, byte[] glyphless, File target) throws IOException {
            edit(entry, target, (pdf, page) -> addText(pdf, page, words, glyphless));
        }

        /**
         * Writes a one-page copy with a signature picture drawn on it. The box is given as fractions of
         * the displayed page. This is a visual mark, not a cryptographic signature.
         */
        void sign(Book.Page entry, Bitmap signature, float x, float y, float width, float height,
                  File target) throws IOException {
            edit(entry, target, (pdf, page) -> {
                PDRectangle box = page.getCropBox();
                float[] m = Stamp.matrix(x, y, width, height, box.getLowerLeftX(), box.getLowerLeftY(),
                    box.getWidth(), box.getHeight(), page.getRotation());
                PDImageXObject image = LosslessFactory.createFromImage(pdf, signature);
                try (PDPageContentStream content = new PDPageContentStream(
                        pdf, page, PDPageContentStream.AppendMode.APPEND, true, true)) {
                    content.drawImage(image, new Matrix(m[0], m[1], m[2], m[3], m[4], m[5]));
                }
            });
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

    /** A word found on a page image. Position and size are fractions of the displayed page. */
    static final class Word {
        final String text;
        final float x, y, width, height;

        Word(String text, float x, float y, float width, float height) {
            this.text = text;
            this.x = x;
            this.y = y;
            this.width = width;
            this.height = height;
        }
    }

    static void searchable(Book.Page entry, List<Word> words, byte[] glyphless, File target) throws IOException {
        try (Sources sources = new Sources()) {
            sources.searchable(entry, words, glyphless, target);
        }
    }

    private static void addText(PDDocument pdf, PDPage page, List<Word> words, byte[] glyphless) throws IOException {
        PDRectangle box = page.getCropBox();
        if (page.getResources() == null) page.setResources(new PDResources());
        COSDictionary resources = page.getResources().getCOSObject();
        COSDictionary fonts = (COSDictionary) resources.getDictionaryObject(COSName.FONT);
        COSDictionary copy = fonts == null ? new COSDictionary() : new COSDictionary(fonts);
        COSName name = COSName.getPDFName("PDFolioText");
        copy.setItem(name, glyphlessFont(pdf, glyphless));
        resources.setItem(COSName.FONT, copy);
        StringBuilder text = new StringBuilder("BT 3 Tr /PDFolioText 1 Tf\n");
        for (Word word : words) {
            StringBuilder codes = new StringBuilder();
            for (int i = 0; i < word.text.length(); i++) {
                char c = word.text.charAt(i);
                if (!Character.isSurrogate(c) && !Character.isISOControl(c)) {
                    codes.append(String.format("%04X", (int) c));
                }
            }
            if (codes.length() == 0) continue;
            // Every character is half a unit wide; stretch the word to its box.
            float length = codes.length() / 4 * .5f;
            float[] m = Stamp.matrix(word.x, word.y, word.width, word.height, box.getLowerLeftX(),
                box.getLowerLeftY(), box.getWidth(), box.getHeight(), page.getRotation());
            text.append(String.format(Locale.ROOT, "%.4f %.4f %.4f %.4f %.3f %.3f Tm <%s> Tj\n",
                m[0] / length, m[1] / length, m[2], m[3], m[4], m[5], codes));
        }
        text.append("ET\n");
        try (PDPageContentStream content = new PDPageContentStream(
                pdf, page, PDPageContentStream.AppendMode.APPEND, true, true)) {
            content.appendRawCommands(text.toString());
        }
    }

    private static COSDictionary glyphlessFont(PDDocument pdf, byte[] program) throws IOException {
        COSStream file = stream(pdf, program);
        file.setInt(COSName.getPDFName("Length1"), program.length);
        byte[] toFirstGlyph = new byte[2 * 65536];
        for (int i = 1; i < toFirstGlyph.length; i += 2) toFirstGlyph[i] = 1;

        COSDictionary descriptor = dictionary("FontDescriptor", null);
        descriptor.setItem(COSName.getPDFName("FontName"), COSName.getPDFName("GlyphLessFont"));
        descriptor.setInt(COSName.getPDFName("Flags"), 5);
        descriptor.setItem(COSName.getPDFName("FontBBox"), new PDRectangle(0, 0, 500, 1000));
        descriptor.setInt(COSName.getPDFName("Ascent"), 1000);
        descriptor.setInt(COSName.getPDFName("Descent"), -1);
        descriptor.setInt(COSName.getPDFName("CapHeight"), 1000);
        descriptor.setInt(COSName.getPDFName("ItalicAngle"), 0);
        descriptor.setInt(COSName.getPDFName("StemV"), 80);
        descriptor.setItem(COSName.getPDFName("FontFile2"), file);

        COSDictionary system = new COSDictionary();
        system.setString(COSName.getPDFName("Registry"), "Adobe");
        system.setString(COSName.getPDFName("Ordering"), "Identity");
        system.setInt(COSName.getPDFName("Supplement"), 0);

        COSDictionary glyphs = dictionary("Font", "CIDFontType2");
        glyphs.setItem(COSName.getPDFName("BaseFont"), COSName.getPDFName("GlyphLessFont"));
        glyphs.setItem(COSName.getPDFName("CIDSystemInfo"), system);
        glyphs.setItem(COSName.getPDFName("FontDescriptor"), descriptor);
        glyphs.setItem(COSName.getPDFName("CIDToGIDMap"), stream(pdf, toFirstGlyph));
        glyphs.setInt(COSName.getPDFName("DW"), 500);
        COSArray descendants = new COSArray();
        descendants.add(glyphs);

        COSDictionary font = dictionary("Font", "Type0");
        font.setItem(COSName.getPDFName("BaseFont"), COSName.getPDFName("GlyphLessFont"));
        font.setItem(COSName.getPDFName("Encoding"), COSName.getPDFName("Identity-H"));
        font.setItem(COSName.getPDFName("DescendantFonts"), descendants);
        font.setItem(COSName.getPDFName("ToUnicode"), stream(pdf, toUnicode()));
        return font;
    }

    private static COSDictionary dictionary(String type, String subtype) {
        COSDictionary result = new COSDictionary();
        result.setItem(COSName.TYPE, COSName.getPDFName(type));
        if (subtype != null) result.setItem(COSName.SUBTYPE, COSName.getPDFName(subtype));
        return result;
    }

    private static COSStream stream(PDDocument pdf, byte[] data) throws IOException {
        COSStream stream = pdf.getDocument().createCOSStream();
        try (OutputStream out = stream.createOutputStream(COSName.FLATE_DECODE)) {
            out.write(data);
        }
        return stream;
    }

    /** Maps every code to the same UTF-16 value, one high byte per range as the format requires. */
    private static byte[] toUnicode() {
        StringBuilder map = new StringBuilder("/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
            + "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
            + "/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
            + "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n");
        for (int high = 0; high < 256; high++) {
            if (high % 100 == 0) map.append(Math.min(100, 256 - high)).append(" beginbfrange\n");
            map.append(String.format("<%02X00> <%02XFF> <%02X00>\n", high, high, high));
            if (high % 100 == 99 || high == 255) map.append("endbfrange\n");
        }
        map.append("endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n");
        return map.toString().getBytes(StandardCharsets.US_ASCII);
    }

    static void blank(File target, float width, float height) throws IOException {
        try (PDDocument pdf = new PDDocument()) {
            pdf.addPage(new PDPage(new PDRectangle(width, height)));
            pdf.save(target);
        }
    }

    static float[] size(Book.Page entry) throws IOException {
        try (Sources sources = new Sources()) {
            return sources.size(entry);
        }
    }

    static void sign(Book.Page entry, Bitmap signature, float x, float y, float width, float height,
                     File target) throws IOException {
        try (Sources sources = new Sources()) {
            sources.sign(entry, signature, x, y, width, height, target);
        }
    }
}
