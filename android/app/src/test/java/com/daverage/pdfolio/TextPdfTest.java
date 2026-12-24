package com.daverage.pdfolio;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;

public class TextPdfTest {
    @Test public void readsTheUsualEncodings() {
        assertEquals("Café €", TextPdf.decode("Café €".getBytes(StandardCharsets.UTF_8)));
        assertEquals("Café", TextPdf.decode("\uFEFFCafé".getBytes(StandardCharsets.UTF_8)));
        assertEquals("Café", TextPdf.decode("Café".getBytes(StandardCharsets.UTF_16)));
        assertEquals("Café €", TextPdf.decode("Café €".getBytes(Charset.forName("windows-1252"))));
    }

    @Test public void onlyPlainTextIsConverted() {
        assertTrue(TextPdf.accepts(null, "Notes.MD"));
        assertTrue(TextPdf.accepts("text/plain", "Document"));
        assertFalse(TextPdf.accepts("text/html", "page.html"));
        assertFalse(TextPdf.accepts("application/pdf", "a.pdf"));
    }
}
