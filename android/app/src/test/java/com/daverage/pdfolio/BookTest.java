package com.daverage.pdfolio;

import static org.junit.Assert.*;
import org.junit.Test;
import org.junit.Rule;
import org.junit.rules.TemporaryFolder;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import com.tom_roush.pdfbox.cos.COSName;
import com.tom_roush.pdfbox.pdmodel.*;
import com.tom_roush.pdfbox.pdmodel.common.PDRectangle;
import com.tom_roush.pdfbox.pdmodel.common.PDStream;

public class BookTest {
    @Rule public TemporaryFolder tmp = new TemporaryFolder();

    private Book book() {
        Book book = new Book();
        List<Book.Page> pages = new ArrayList<>();
        for (int i=0; i<5; i++) pages.add(new Book.Page(null, "test", i, 0));
        book.add(pages);
        return book;
    }

    private String order(Book book) {
        StringBuilder s = new StringBuilder();
        for (Book.Page page : book.snapshot(false)) s.append(page.index);
        return s.toString();
    }

    @Test public void moveIntoGaps() {
        Book b = book();
        b.move(0, 3);
        assertEquals("12034", order(b));
        b.move(4, 0);
        assertEquals("41203", order(b));
        b.move(1, 5);
        assertEquals("42031", order(b));
        b.undo();
        assertEquals("41203", order(b));
    }

    @Test public void selectedGroupAndNudge() {
        Book b = book();
        b.toggle(3);
        b.toggle(1);
        b.move(3, 3);
        assertEquals("02134", order(b));
        b.nudge(1);
        assertEquals("02413", order(b));
        b.nudge(1);
        assertEquals("02413", order(b));
        b.nudge(-1);
        assertEquals("02134", order(b));
        assertEquals(1, b.snapshot(true).get(0).index);
    }

    @Test public void rotateRemoveAndUndo() {
        Book b = book();
        b.toggle(2);
        b.rotate();
        assertEquals(90, b.get(2).angle);
        b.remove();
        assertEquals("0134", order(b));
        b.undo();
        assertEquals(90, b.get(2).angle);
        b.undo();
        assertEquals(0, b.get(2).angle);
        assertEquals(0, b.count());
    }

    private File create(String... labels) throws Exception {
        File f = tmp.newFile();
        try (PDDocument pdf = new PDDocument()) {
            for (String label : labels) {
                PDPage p = new PDPage(new PDRectangle(320,440));
                p.setResources(new PDResources());
                p.setRotation(90);
                PDStream stream = new PDStream(pdf);
                try (OutputStream out = stream.createOutputStream()) {
                    out.write(("BT (" + label + ") Tj ET").getBytes(StandardCharsets.US_ASCII));
                }
                p.setContents(stream);
                pdf.addPage(p);
            }
            pdf.save(f);
        }
        return f;
    }

    @Test public void splitAndInterleaveWithoutRasterisation() throws Exception {
        File original = create("FIRST", "OMITTED", "THIRD");
        File other = create("NEXT");
        Book b = new Book();
        b.add(PdfPages.inspect(original, "first"));
        b.add(PdfPages.inspect(other, "other"));
        b.move(3, 1);
        b.toggle(0);
        b.rotate();
        b.toggle(1);
        b.toggle(3);
        File output = tmp.newFile();
        PdfPages.export(b.snapshot(true),output);
        try (PDDocument doc = PDDocument.load(output)) {
            assertEquals(3,doc.getNumberOfPages());
            assertEquals(180,doc.getPage(0).getRotation());
            assertEquals(90,doc.getPage(1).getRotation());
            int i = 0;
            for (String expected : new String[]{"FIRST","NEXT","THIRD"}) {
                PDPage page = doc.getPage(i++);
                assertNotNull(page.getResources());
                assertNotNull(page.getCOSObject().getDictionaryObject(COSName.CONTENTS));
                byte[] bytes = new byte[64];
                try (InputStream in = page.getContents()) {
                    assertTrue(new String(bytes,0,in.read(bytes),StandardCharsets.US_ASCII).contains(expected));
                }
            }
        }
        byte[] raw = java.nio.file.Files.readAllBytes(output.toPath());
        assertFalse(new String(raw,StandardCharsets.ISO_8859_1).contains("OMITTED"));
        try (PDDocument untouched = PDDocument.load(original)) {
            assertEquals(3,untouched.getNumberOfPages());
            assertEquals(90,untouched.getPage(0).getRotation());
        }
    }

    private String ranges(List<int[]> list) {
        StringBuilder s = new StringBuilder();
        for (int[] range : list) s.append(range[0]).append(':').append(range[1]).append(' ');
        return s.toString().trim();
    }

    @Test public void splitRanges() {
        assertEquals("0:2 2:5 5:7", ranges(Split.before(Arrays.asList(0, 2, 5), 7)));
        assertEquals("0:3 3:6 6:7", ranges(Split.every(3, 7)));
        assertEquals("0:7", ranges(Split.every(Integer.MAX_VALUE, 7)));
        assertEquals("", ranges(Split.every(0, 7)));
        assertEquals("3 files: pages 1–2, 3–5, 6–7", Split.describe(Split.before(Arrays.asList(2, 5), 7)));
    }

    @Test public void duplicateInsertAndReplace() {
        Book b = book();
        b.toggle(1);
        b.duplicate();
        assertEquals("011234", order(b));
        assertEquals(1, b.count());
        assertTrue(b.checked(2));
        assertEquals(3, b.insertionPoint());
        b.insert(3, new Book.Page(null, "blank", 9, 0));
        assertEquals("0119234", order(b));
        assertTrue(b.replace(b.get(0), new Book.Page(null, "signed", 8, 0)));
        assertEquals("8119234", order(b));
        b.undo();
        b.undo();
        b.undo();
        assertEquals("01234", order(b));
    }

    @Test public void arrangementSurvivesRestart() throws Exception {
        File original = create("A", "B");
        File manifest = new File(original.getParentFile(), "pages.txt");
        Book b = new Book();
        b.add(PdfPages.inspect(original, "tab\tname"));
        b.toggle(1);
        b.rotate();
        b.move(1, 0);
        b.save(manifest);
        Book restored = new Book();
        restored.load(manifest);
        assertEquals("10", order(restored));
        assertEquals(90, restored.get(0).angle);
        assertEquals("tab name", restored.get(0).name);
        assertTrue(original.delete());
        restored.load(manifest);
        assertEquals(0, restored.size());
    }

    @Test public void passwordProtectAndUnlock() throws Exception {
        File original = create("SECRET");
        File locked = tmp.newFile();
        PdfPages.export(PdfPages.inspect(original, "x"), locked, false, "pa55");
        assertThrows(PdfPages.Locked.class, () -> PdfPages.inspect(locked, "x"));
        File open = tmp.newFile();
        assertThrows(PdfPages.Locked.class, () -> PdfPages.unlock(locked, "wrong", open));
        PdfPages.unlock(locked, "pa55", open);
        assertEquals(1, PdfPages.inspect(open, "x").size());
    }

    @Test public void signatureFollowsPageRotation() {
        // Upright: the box sits where it was drawn, with PDF's y axis pointing up.
        assertArrayEquals(new float[]{50, 0, 0, 20, 10, 160},
            Stamp.matrix(.1f, .1f, .5f, .1f, 0, 0, 100, 200, 0), .001f);
        // Quarter turn: image "right" runs up the page, image "up" runs towards -x.
        assertArrayEquals(new float[]{0, 100, -10, 0, 20, 20},
            Stamp.matrix(.1f, .1f, .5f, .1f, 0, 0, 100, 200, 90), .001f);
        assertArrayEquals(new float[]{-50, 0, 0, -20, 90, 40},
            Stamp.matrix(.1f, .1f, .5f, .1f, 0, 0, 100, 200, 180), .001f);
        assertArrayEquals(new float[]{0, -100, 10, 0, 80, 180},
            Stamp.matrix(.1f, .1f, .5f, .1f, 0, 0, 100, 200, 270), .001f);
    }

    @Test public void updateRules() {
        assertTrue(Release.newer("v0.10.0", "0.9.9"));
        assertFalse(Release.newer("0.8.0", "0.8.0"));
        assertFalse(Release.newer("1.0.0-beta", "0.8.0"));
        assertEquals("ab12", Release.checksum("cd34  other\nAB12  " + Release.APK + "\n", Release.APK));
        assertNull(Release.checksum("cd34  other\n", Release.APK));
    }
}
