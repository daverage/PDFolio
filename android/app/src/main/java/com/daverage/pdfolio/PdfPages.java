package com.daverage.pdfolio;

import com.tom_roush.pdfbox.cos.COSDictionary;
import com.tom_roush.pdfbox.cos.COSName;
import com.tom_roush.pdfbox.io.MemoryUsageSetting;
import com.tom_roush.pdfbox.multipdf.PDFCloneUtility;
import com.tom_roush.pdfbox.pdmodel.PDDocument;
import com.tom_roush.pdfbox.pdmodel.PDPage;
import com.tom_roush.pdfbox.pdmodel.encryption.InvalidPasswordException;
import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Read a source at most once per export, even when its pages are interleaved. */
final class PdfPages {
    private static MemoryUsageSetting scratch(File file) {
        return MemoryUsageSetting.setupMixed(8L * 1024 * 1024).setTempDir(file.getParentFile());
    }

    static List<Book.Page> inspect(File file, String name) throws IOException {
        List<Book.Page> pages = new ArrayList<>();
        try (PDDocument pdf = PDDocument.load(file, scratch(file))) {
            if (pdf.isEncrypted()) throw new IOException("Choose an unprotected PDF.");
            if (pdf.getDocumentCatalog().getCOSObject().containsKey(COSName.ACRO_FORM)) {
                throw new IOException("Form and signature PDFs aren’t supported. Use a flattened copy.");
            }
            for (PDPage ignored : pdf.getPages()) pages.add(new Book.Page(file, name, pages.size(), 0));
        } catch (InvalidPasswordException e) {
            throw new IOException("Choose an unprotected PDF.", e);
        }
        if (pages.isEmpty()) throw new IOException("This PDF contains no pages.");
        return pages;
    }

    static void export(List<Book.Page> pages, File target) throws IOException {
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
            out.save(target);
        }
        try (PDDocument check = PDDocument.load(target, scratch(target))) {
            if (check.getNumberOfPages() != pages.size()) throw new IOException("Page count changed during export.");
        }
    }
}
