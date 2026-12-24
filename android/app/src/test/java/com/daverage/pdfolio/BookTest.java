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
}
