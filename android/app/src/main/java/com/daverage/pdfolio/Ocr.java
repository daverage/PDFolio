package com.daverage.pdfolio;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Rect;

import com.googlecode.tesseract.android.ResultIterator;
import com.googlecode.tesseract.android.TessBaseAPI;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;

/** Tesseract text recognition in one language. Use from one worker thread. */
final class Ocr implements AutoCloseable {
    private final TessBaseAPI engine = new TessBaseAPI();

    Ocr(Context context, Language language) throws IOException {
        File data = language.file(context);
        if (language == Language.ENGLISH && !data.isFile()) {
            data.getParentFile().mkdirs();
            File part = new File(data.getPath() + ".part");
            try (InputStream in = context.getAssets().open("tessdata/eng.traineddata");
                 OutputStream out = new FileOutputStream(part)) {
                FilesIO.copy(in, out);
            }
            if (!part.renameTo(data)) throw new IOException("Couldn’t set up text recognition. Check free storage.");
        }
        if (!data.isFile()) throw new IOException("Download " + language.name + " first.");
        if (!engine.init(Language.root(context).getAbsolutePath(), language.code)) {
            data.delete();
            throw new IOException("Couldn’t start text recognition. Try again.");
        }
    }

    /** The invisible font for the searchable text layer. */
    static byte[] font(Context context) throws IOException {
        try (InputStream in = context.getAssets().open("glyphless.ttf")) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            FilesIO.copy(in, out);
            return out.toByteArray();
        }
    }

    List<PdfPages.Word> words(Bitmap page) {
        List<PdfPages.Word> words = new ArrayList<>();
        engine.setImage(page);
        engine.getUTF8Text();
        ResultIterator found = engine.getResultIterator();
        if (found == null) return words;
        int level = TessBaseAPI.PageIteratorLevel.RIL_WORD;
        found.begin();
        do {
            String text = found.getUTF8Text(level);
            Rect box = found.getBoundingRect(level);
            if (text == null || text.trim().isEmpty() || found.confidence(level) < 30) continue;
            words.add(new PdfPages.Word(text.trim(), box.left / (float) page.getWidth(),
                box.top / (float) page.getHeight(), box.width() / (float) page.getWidth(),
                box.height() / (float) page.getHeight()));
        } while (found.next(level));
        found.delete();
        engine.clear();
        return words;
    }

    @Override public void close() { engine.recycle(); }
}
