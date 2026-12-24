package com.daverage.pdfolio;

import android.graphics.Bitmap;

import com.tom_roush.pdfbox.cos.COSName;
import com.tom_roush.pdfbox.cos.COSStream;
import com.tom_roush.pdfbox.io.MemoryUsageSetting;
import com.tom_roush.pdfbox.pdmodel.PDDocument;
import com.tom_roush.pdfbox.pdmodel.PDResources;
import com.tom_roush.pdfbox.pdmodel.graphics.PDXObject;
import com.tom_roush.pdfbox.pdmodel.graphics.form.PDFormXObject;
import com.tom_roush.pdfbox.pdmodel.graphics.image.PDImageXObject;
import com.tom_roush.pdfbox.text.PDFTextStripper;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Set;

/** Reads text and pictures out of a PDF that export() wrote from the chosen pages. */
final class Extract {
    private static PDDocument open(File file) throws IOException {
        return PDDocument.load(file, MemoryUsageSetting.setupMixed(8L * 1024 * 1024).setTempDir(file.getParentFile()));
    }

    /** The text of each page, trimmed. Empty for a page that is only a picture. */
    static List<String> text(File file) throws IOException {
        List<String> pages = new ArrayList<>();
        try (PDDocument pdf = open(file)) {
            PDFTextStripper stripper = new PDFTextStripper();
            stripper.setSortByPosition(true);
            for (int i = 1; i <= pdf.getNumberOfPages(); i++) {
                stripper.setStartPage(i);
                stripper.setEndPage(i);
                pages.add(stripper.getText(pdf).trim());
            }
        }
        return pages;
    }

    /** Writes each distinct picture into the folder, named by the page it first appears on. */
    static List<File> pictures(File file, File folder) throws IOException {
        List<File> saved = new ArrayList<>();
        try (PDDocument pdf = open(file)) {
            Set<String> seen = new HashSet<>();
            IdentityHashMap<COSStream, Boolean> visited = new IdentityHashMap<>();
            for (int i = 0; i < pdf.getNumberOfPages(); i++) {
                walk(pdf.getPage(i).getResources(), i + 1, folder, visited, seen, saved);
            }
        }
        return saved;
    }

    private static void walk(PDResources resources, int page, File folder, IdentityHashMap<COSStream, Boolean> visited,
                             Set<String> seen, List<File> saved) throws IOException {
        if (resources == null) return;
        for (COSName name : resources.getXObjectNames()) {
            PDXObject object = resources.getXObject(name);
            if (visited.put(object.getCOSObject(), true) != null) continue;
            if (object instanceof PDFormXObject) {
                walk(((PDFormXObject) object).getResources(), page, folder, visited, seen, saved);
            } else if (object instanceof PDImageXObject) {
                save((PDImageXObject) object, page, folder, seen, saved);
            }
        }
    }

    private static void save(PDImageXObject image, int page, File folder, Set<String> seen, List<File> saved)
            throws IOException {
        long area = (long) image.getWidth() * image.getHeight();
        // Masks and tiny decorations are not pictures; enormous ones would exhaust phone memory.
        if (image.isStencil() || image.getWidth() < 16 || image.getHeight() < 16 || area > 40_000_000L) return;
        COSStream stream = image.getCOSObject();
        String space = image.getColorSpace().getName();
        // A plain JPEG can be copied as it is, without losing quality.
        boolean jpeg = COSName.DCT_DECODE.equals(stream.getFilters()) && !stream.containsKey(COSName.SMASK)
            && !stream.containsKey(COSName.MASK) && ("DeviceRGB".equals(space) || "DeviceGray".equals(space));
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        if (jpeg) {
            try (InputStream in = image.createInputStream(Collections.singletonList(COSName.DCT_DECODE.getName()))) {
                FilesIO.copy(in, bytes);
            }
        } else {
            Bitmap bitmap = image.getImage();
            bitmap.compress(Bitmap.CompressFormat.PNG, 100, bytes);
            bitmap.recycle();
        }
        byte[] data = bytes.toByteArray();
        try {
            if (!seen.add(Arrays.toString(MessageDigest.getInstance("SHA-256").digest(data)))) return;
        } catch (NoSuchAlgorithmException e) {
            throw new IOException(e);
        }
        File out = new File(folder, "Page " + page + " picture " + (saved.size() + 1) + (jpeg ? ".jpg" : ".png"));
        try (OutputStream stream2 = new FileOutputStream(out)) {
            stream2.write(data);
        }
        saved.add(out);
    }
}
