package com.daverage.pdfolio;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

import java.io.File;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

public class PortedToolsTest {
    private static Book book(String... pages) {
        Book book = new Book();
        List<Book.Page> added = new ArrayList<>();
        for (String page : pages) added.add(new Book.Page(new File(page.substring(0, 1)), page, 0, 0));
        book.add(added);
        return book;
    }

    private static List<String> names(Book book) {
        List<String> names = new ArrayList<>();
        for (Book.Page page : book.snapshot(false)) names.add(page.name);
        return names;
    }

    @Test public void interleavesTwoFilesWithReversedBacks() {
        Book book = book("a1", "a2", "a3", "b3", "b2");
        book.interleave(true);
        assertEquals(Arrays.asList("a1", "b2", "a2", "b3", "a3"), names(book));
        book.undo();
        assertEquals(Arrays.asList("a1", "a2", "a3", "b3", "b2"), names(book));
    }

    @Test public void interleavesSeparateScansByHalf() {
        Book book = book("p1", "q2", "r1", "s2");
        book.interleave(false);
        assertEquals(Arrays.asList("p1", "r1", "q2", "s2"), names(book));
    }

    @Test public void replacesSeveralPagesInOneUndo() {
        Book book = book("a1", "a2");
        Book.Page one = book.get(0), two = book.get(1);
        book.toggle(1);
        java.util.Map<Book.Page, Book.Page> changes = new java.util.HashMap<>();
        changes.put(one, new Book.Page(one.file, "x", 0, 0));
        changes.put(two, new Book.Page(two.file, "y", 0, 0));
        book.replaceAll(changes);
        assertEquals(Arrays.asList("x", "y"), names(book));
        assertEquals(1, book.count());
        book.undo();
        assertEquals(Arrays.asList("a1", "a2"), names(book));
    }

    /** Grey paper in shadow on one side, with a dark stroke across it. */
    private static int[] shadowed(int width, int height) {
        int[] pixels = new int[width * height];
        for (int y = 0; y < height; y++) {
            for (int x = 0; x < width; x++) {
                int paper = 120 + 100 * x / width;
                int v = y >= 100 && y < 106 ? paper / 5 : paper;
                pixels[y * width + x] = 0xff000000 | v << 16 | v << 8 | v;
            }
        }
        return pixels;
    }

    @Test public void removingShadowsWhitensPaperAndKeepsInk() {
        int[] pixels = shadowed(1200, 240);
        Enhance.apply(pixels, 1200, 240, true, false, false);
        for (int x : new int[]{5, 600, 1195}) {
            assertTrue((pixels[40 * 1200 + x] & 255) > 240);
            assertTrue((pixels[102 * 1200 + x] & 255) < 90);
        }
    }

    @Test public void blackAndWhiteHasOnlyTwoTones() {
        int[] pixels = shadowed(1200, 240);
        Enhance.apply(pixels, 1200, 240, false, true, true);
        assertEquals(0xffffffff, pixels[40 * 1200 + 600]);
        assertEquals(0xff000000, pixels[102 * 1200 + 600]);
        assertEquals(2, Arrays.stream(pixels).distinct().count());
    }

    @Test public void keepsOriginalPageNumberAcrossRestarts() throws java.io.IOException {
        File dir = java.nio.file.Files.createTempDirectory("book").toFile();
        File source = new File(dir, "flat.pdf");
        assertTrue(source.createNewFile());
        Book book = new Book();
        book.add(Collections.singletonList(new Book.Page(source, "Report", 0, 90, 4)));
        File manifest = new File(dir, "pages.txt");
        book.save(manifest);
        Book restored = new Book();
        restored.load(manifest);
        assertEquals(4, restored.get(0).shown);
        assertEquals(0, restored.get(0).index);
    }
}
