package com.daverage.pdfolio;

import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.pdf.PdfDocument;
import android.text.StaticLayout;
import android.text.TextPaint;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.util.Locale;

/** Plain text as A4 pages, in a fixed-width face so columns stay lined up. */
final class TextPdf {
    private static final int WIDTH = 595, HEIGHT = 842, MARGIN = 48, LIMIT = 1_000_000;

    static boolean accepts(String mime, String name) {
        String lower = name.toLowerCase(Locale.ROOT);
        if (lower.endsWith(".txt") || lower.endsWith(".md") || lower.endsWith(".csv") || lower.endsWith(".log")) {
            return true;
        }
        // Web pages would come out as their source code.
        return mime != null && mime.startsWith("text/") && !mime.equals("text/html") && !mime.equals("text/rtf");
    }

    static String decode(byte[] raw) {
        if (raw.length >= 2 && ((raw[0] == -1 && raw[1] == -2) || (raw[0] == -2 && raw[1] == -1))) {
            return new String(raw, StandardCharsets.UTF_16);
        }
        String text;
        try {
            text = StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(raw)).toString();
        } catch (CharacterCodingException e) {
            text = new String(raw, Charset.forName("windows-1252"));
        }
        return text.startsWith("\uFEFF") ? text.substring(1) : text;
    }

    static void write(String text, File output) throws IOException {
        if (text.trim().isEmpty()) throw new IOException("That text is empty.");
        if (text.length() > LIMIT) throw new IOException("That text file is too long.");
        text = text.replace("\r\n", "\n");
        TextPaint paint = new TextPaint(TextPaint.ANTI_ALIAS_FLAG);
        paint.setTypeface(Typeface.MONOSPACE);
        paint.setTextSize(10);
        paint.setColor(Color.BLACK);
        StaticLayout layout = StaticLayout.Builder
            .obtain(text, 0, text.length(), paint, WIDTH - 2 * MARGIN).build();
        PdfDocument document = new PdfDocument();
        try {
            for (int line = 0, number = 1; line < layout.getLineCount(); number++) {
                int top = layout.getLineTop(line);
                int end = line + 1;
                while (end < layout.getLineCount() && layout.getLineBottom(end) - top <= HEIGHT - 2 * MARGIN) end++;
                PdfDocument.Page page = document.startPage(
                    new PdfDocument.PageInfo.Builder(WIDTH, HEIGHT, number).create());
                Canvas canvas = page.getCanvas();
                canvas.translate(MARGIN, MARGIN - top);
                canvas.clipRect(0, top, WIDTH - 2 * MARGIN, layout.getLineBottom(end - 1));
                layout.draw(canvas);
                document.finishPage(page);
                line = end;
            }
            try (OutputStream out = new FileOutputStream(output)) {
                document.writeTo(out);
            }
        } finally {
            document.close();
        }
    }
}
