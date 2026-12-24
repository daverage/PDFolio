package com.daverage.pdfolio;

import android.content.ContentResolver;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.util.LruCache;
import android.provider.DocumentsContract;
import android.widget.ImageView;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Activity-independent work queue. Only the main thread modifies the arrangement. */
final class Workspace {
    final Book book = new Book();
    private final ContentResolver resolver;
    private final File folder, exports, manifest;
    /** Sources waiting for a password. */
    final ArrayDeque<FilesIO.NeedsPassword> locked = new ArrayDeque<>();
    private final List<File> parts = new ArrayList<>();
    private final List<String> partNames = new ArrayList<>();
    private final Context context;
    /** A tool chosen on the start screen, to run once its files have arrived. */
    Tool next;
    /** Progress of a long job, shown while busy. Null otherwise. */
    String status;
    /** A long job checks this between pages. */
    volatile boolean cancelled;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final LruCache<Book.Page, Bitmap> cache = new LruCache<Book.Page, Bitmap>(12 * 1024 * 1024) {
        @Override protected int sizeOf(Book.Page page, Bitmap bitmap) { return bitmap.getByteCount(); }
    };
    MainActivity screen;
    File pending;
    boolean share;
    boolean busy;
    private Runnable completion;
    private boolean closed;

    Workspace(Context context) {
        this.context = context.getApplicationContext();
        resolver = context.getApplicationContext().getContentResolver();
        // Sources live in app storage so the arrangement is still there after the app is closed.
        folder = new File(context.getFilesDir(), "session");
        folder.mkdirs();
        exports = new File(context.getCacheDir(), "exports");
        exports.mkdirs();
        manifest = new File(folder, "pages.txt");
        book.load(manifest);
        Set<String> used = new HashSet<>();
        used.add(manifest.getName());
        for (Book.Page page : book.snapshot(false)) used.add(page.file.getName());
        File[] files = folder.listFiles();
        if (files != null) for (File file : files) if (!used.contains(file.getName())) file.delete();
        files = exports.listFiles();
        if (files != null) for (File file : files) delete(file);
    }

    private static void delete(File file) {
        File[] inside = file.listFiles();
        if (inside != null) for (File child : inside) child.delete();
        file.delete();
    }

    void persist() {
        try {
            book.save(manifest);
        } catch (IOException e) {
            if (screen != null) screen.message("Couldn’t save your place. Check free storage.");
        }
    }

    /** Forgets every page and deletes the working copies. */
    void startOver() {
        if (busy) return;
        book.clear();
        cache.evictAll();
        next = null;
        persist();
        worker.execute(() -> {
            File[] files = folder.listFiles();
            if (files != null) for (File file : files) if (!file.equals(manifest)) file.delete();
        });
    }

    void attach(MainActivity activity) {
        screen = activity;
        if (completion != null) {
            Runnable ready = completion;
            completion = null;
            ready.run();
        } else screen.refresh();
    }

    void close() {
        closed = true;
        screen = null;
        worker.shutdown();
        cache.evictAll();
    }

    private interface Job { Runnable run() throws IOException; }

    private void submit(Job job) {
        if (busy) return;
        busy = true;
        screen.refresh();
        worker.execute(() -> {
            try {
                finish(job.run());
            } catch (Exception | OutOfMemoryError e) {
                String message = e instanceof IOException && e.getMessage() != null
                    ? e.getMessage() : "Couldn’t process this document. Try a smaller file.";
                finish(() -> screen.message(message));
            }
        });
    }

    private void finish(Runnable action) {
        main.post(() -> {
            if (closed) return;
            Runnable result = () -> {
                busy = false;
                status = null;
                action.run();
                screen.refresh();
            };
            if (screen == null) completion = result;
            else result.run();
        });
    }

    void add(List<Uri> files) {
        submit(() -> {
            List<Book.Page> added = new ArrayList<>();
            List<String> errors = new ArrayList<>();
            List<FilesIO.NeedsPassword> waiting = new ArrayList<>();
            for (Uri uri : files) {
                try {
                    added.addAll(FilesIO.read(resolver, uri, folder));
                } catch (FilesIO.NeedsPassword e) {
                    waiting.add(e);
                } catch (IOException | RuntimeException e) {
                    errors.add(e instanceof IOException && e.getMessage() != null
                        ? e.getMessage() : "Choose a readable PDF or photo.");
                }
            }
            return () -> {
                book.add(added);
                locked.addAll(waiting);
                if (added.isEmpty() && waiting.isEmpty()) next = null;
                if (!errors.isEmpty()) screen.message(errors.size() + " file(s) skipped. " + errors.get(0));
            };
        });
    }

    /** Text shared on its own, without a file. */
    void addText(String text) {
        submit(() -> {
            File file = File.createTempFile("text", ".pdf", folder);
            TextPdf.write(text, file);
            List<Book.Page> added = PdfPages.inspect(file, "Shared text");
            return () -> book.add(added);
        });
    }

    /** Takes in whatever has been printed to PDFolio since last time. */
    boolean printed() {
        File[] waiting = Printing.inbox(context).listFiles((dir, name) -> name.endsWith(".pdf"));
        if (busy || waiting == null || waiting.length == 0) return false;
        Arrays.sort(waiting, Comparator.comparingLong(File::lastModified));
        submit(() -> {
            List<Book.Page> added = new ArrayList<>();
            int failed = 0;
            for (File file : waiting) {
                File source = File.createTempFile("source", ".pdf", folder);
                if (!file.renameTo(source)) continue;
                try {
                    added.addAll(PdfPages.inspect(source, file.getName()));
                } catch (IOException | RuntimeException e) {
                    source.delete();
                    failed++;
                }
            }
            int skipped = failed;
            return () -> {
                book.add(added);
                if (skipped > 0) screen.message(skipped + " printed file(s) couldn’t be read.");
            };
        });
        return true;
    }

    void unlock(FilesIO.NeedsPassword source, String password) {
        submit(() -> {
            File plain = File.createTempFile("source", ".pdf", folder);
            List<Book.Page> pages;
            try {
                PdfPages.unlock(source.file, password, plain);
                pages = PdfPages.inspect(plain, source.name);
            } catch (PdfPages.Locked e) {
                plain.delete();
                return () -> {
                    locked.addFirst(source);
                    screen.message("That password didn’t work.");
                };
            } catch (IOException | RuntimeException e) {
                plain.delete();
                source.file.delete();
                throw e;
            }
            source.file.delete();
            return () -> book.add(pages);
        });
    }

    /** Reads a camera photo so its corners can be chosen. */
    void openCapture(File photo) {
        submit(() -> {
            Bitmap picture = FilesIO.picture(photo, 2600);
            photo.delete();
            return () -> screen.crop(picture);
        });
    }

    void addScan(Bitmap photo, float[] corners) {
        submit(() -> {
            Bitmap flat = FilesIO.straighten(photo, corners);
            File pdf = File.createTempFile("scan", ".pdf", folder);
            FilesIO.bitmapPdf(flat, pdf);
            flat.recycle();
            List<Book.Page> pages = PdfPages.inspect(pdf, "Scan");
            return () -> book.add(pages);
        });
    }

    void blank() {
        int at = book.insertionPoint();
        Book.Page neighbour = book.size() == 0 ? null : book.get(Math.max(0, at - 1));
        submit(() -> {
            float[] size = neighbour == null ? new float[]{595, 842} : PdfPages.size(neighbour);
            File pdf = File.createTempFile("blank", ".pdf", folder);
            PdfPages.blank(pdf, size[0], size[1]);
            Book.Page page = new Book.Page(pdf, "Blank page", 0, 0);
            return () -> book.insert(at, page);
        });
    }

    private Bitmap screenPicture(Book.Page page, int side) throws IOException {
        try {
            return FilesIO.render(page, side);
        } catch (IOException | RuntimeException e) {
            throw new IOException("Couldn’t open this page.", e);
        }
    }

    /** Draws the page before showing where the signature goes. */
    void openSigning(Book.Page page, Bitmap signature) {
        submit(() -> {
            Bitmap picture = screenPicture(page, 1400);
            return () -> screen.place(page, picture, signature);
        });
    }

    void openRedaction(Book.Page page) {
        submit(() -> {
            Bitmap picture = screenPicture(page, 1800);
            return () -> screen.redaction(page, picture);
        });
    }

    void sign(Book.Page page, Bitmap signature, float[] box) {
        submit(() -> {
            File pdf = File.createTempFile("signed", ".pdf", folder);
            PdfPages.sign(page, signature, box[0], box[1], box[2], box[3], pdf);
            Book.Page signed = new Book.Page(pdf, page.name, 0, 0, page.shown);
            return () -> book.replace(page, signed);
        });
    }

    void prepare(boolean selectedOnly, String name, boolean smaller, String password, boolean shareAfter) {
        List<Book.Page> pages = book.snapshot(selectedOnly);
        submit(() -> {
            File temp = File.createTempFile("export", ".pdf", exports);
            try {
                PdfPages.export(pages, temp, smaller, password);
            } catch (IOException | RuntimeException e) {
                temp.delete();
                throw e;
            }
            return () -> {
                pending = temp;
                share = shareAfter;
                screen.destination(name);
            };
        });
    }

    void write(Uri uri) {
        File temp = pending;
        pending = null;
        if (temp == null) {
            screen.message("The save was interrupted. Choose Save PDF again.");
            return;
        }
        if (uri == null) { temp.delete(); return; }
        submit(() -> {
            try { FilesIO.save(resolver, temp, uri); }
            finally { temp.delete(); }
            return () -> screen.saved(uri, share);
        });
    }

    void prepareSplit(List<int[]> ranges, String base) {
        List<Book.Page> pages = book.snapshot(false);
        submit(() -> {
            List<File> files = new ArrayList<>();
            List<String> names = new ArrayList<>();
            for (int[] range : ranges) {
                File temp = File.createTempFile("part", ".pdf", exports);
                PdfPages.export(pages.subList(range[0], range[1]), temp);
                files.add(temp);
                names.add(base + " " + files.size() + ".pdf");
            }
            return chooseFolder(files, names);
        });
    }

    private Runnable chooseFolder(List<File> files, List<String> names) {
        return () -> {
            parts.clear();
            parts.addAll(files);
            partNames.clear();
            partNames.addAll(names);
            screen.folder();
        };
    }

    void writeFolder(Uri tree) {
        if (parts.isEmpty()) {
            if (tree != null) screen.message("Saving was interrupted. Please try again.");
            return;
        }
        List<File> files = new ArrayList<>(parts);
        List<String> names = new ArrayList<>(partNames);
        parts.clear();
        partNames.clear();
        if (tree == null) {
            for (File file : files) file.delete();
            return;
        }
        submit(() -> {
            int written = 0;
            try {
                Uri directory = DocumentsContract.buildDocumentUriUsingTree(tree, DocumentsContract.getTreeDocumentId(tree));
                for (; written < files.size(); written++) {
                    String name = names.get(written);
                    String type = name.endsWith(".pdf") ? "application/pdf" : name.endsWith(".png") ? "image/png" : "image/jpeg";
                    Uri target = DocumentsContract.createDocument(resolver, directory, type, name);
                    if (target == null) throw new IOException("Couldn’t create a file there.");
                    FilesIO.save(resolver, files.get(written), target);
                }
            } catch (IOException | RuntimeException e) {
                throw new IOException("Saved " + written + " of " + files.size() + " files. Choose another folder.", e);
            } finally {
                for (File file : files) file.delete();
            }
            int total = written;
            return () -> screen.message("Saved " + total + (total == 1 ? " file" : " files"));
        });
    }

    private void progress(String text) {
        main.post(() -> {
            if (closed || !busy) return;
            status = text;
            if (screen != null) screen.refresh();
        });
    }

    /** Burns black boxes into a picture of the page, so nothing underneath survives. */
    void redact(Book.Page page, List<float[]> boxes) {
        submit(() -> {
            Bitmap picture = FilesIO.flatten(page);
            Canvas canvas = new Canvas(picture);
            Paint black = new Paint();
            black.setColor(Color.BLACK);
            for (float[] box : boxes) {
                canvas.drawRect((float) Math.floor(box[0] * picture.getWidth()),
                    (float) Math.floor(box[1] * picture.getHeight()),
                    (float) Math.ceil(box[2] * picture.getWidth()),
                    (float) Math.ceil(box[3] * picture.getHeight()), black);
            }
            Book.Page result;
            try (PdfPages.Sources sources = new PdfPages.Sources()) {
                result = picturePage(picture, page, sources);
            }
            return () -> {
                book.replace(page, result);
                screen.message("Redacted. Check the page, then save a new PDF.");
            };
        });
    }

    private Book.Page picturePage(Bitmap picture, Book.Page original, PdfPages.Sources sources) throws IOException {
        float[] size = sources.size(original);
        File pdf = File.createTempFile("flat", ".pdf", folder);
        FilesIO.bitmapPdf(picture, pdf, size[0], size[1]);
        picture.recycle();
        return new Book.Page(pdf, original.name, 0, 0, original.shown);
    }

    void clean(List<Book.Page> pages, boolean shadows, boolean contrast, boolean mono) {
        cancelled = false;
        submit(() -> {
            Map<Book.Page, Book.Page> changes = new HashMap<>();
            try (PdfPages.Sources sources = new PdfPages.Sources()) {
                for (int i = 0; i < pages.size() && !cancelled; i++) {
                    progress("Cleaning page " + (i + 1) + " of " + pages.size() + "…");
                    Bitmap picture = FilesIO.enhance(FilesIO.flatten(pages.get(i)), shadows, contrast, mono);
                    changes.put(pages.get(i), picturePage(picture, pages.get(i), sources));
                }
            }
            return () -> {
                if (cancelled) screen.message("Cancelled. No pages were changed.");
                else book.replaceAll(changes);
            };
        });
    }

    /** Adds searchable text to pages that have none. */
    void recognise(List<Book.Page> pages, Language language) {
        cancelled = false;
        submit(() -> {
            Map<Book.Page, Book.Page> changes = new HashMap<>();
            int skipped = 0, empty = 0;
            byte[] font = Ocr.font(context);
            try (Ocr ocr = new Ocr(context, language); PdfPages.Sources sources = new PdfPages.Sources()) {
                for (int i = 0; i < pages.size() && !cancelled; i++) {
                    progress("Reading page " + (i + 1) + " of " + pages.size() + "…");
                    Book.Page page = pages.get(i);
                    if (sources.hasText(page)) {
                        skipped++;
                        continue;
                    }
                    Bitmap picture = FilesIO.flatten(page);
                    List<PdfPages.Word> words = ocr.words(picture);
                    picture.recycle();
                    if (words.isEmpty()) {
                        empty++;
                        continue;
                    }
                    File pdf = File.createTempFile("text", ".pdf", folder);
                    sources.searchable(page, words, font, pdf);
                    changes.put(page, new Book.Page(pdf, page.name, 0, 0, page.shown));
                }
            }
            String report = changes.size() + (changes.size() == 1 ? " page" : " pages") + " now searchable"
                + (skipped > 0 ? " · " + skipped + " already had text" : "")
                + (empty > 0 ? " · no text found on " + empty : "");
            return () -> {
                if (cancelled) screen.message("Cancelled. No pages were changed.");
                else {
                    book.replaceAll(changes);
                    screen.message(report);
                }
            };
        });
    }

    void download(Language language) {
        cancelled = false;
        submit(() -> {
            progress("Downloading " + language.name + "…");
            boolean done = language.download(context, () -> cancelled,
                percent -> progress("Downloading " + language.name + "… " + percent + "%"));
            return () -> {
                if (done) screen.downloaded(language);
                else screen.message("Download cancelled");
            };
        });
    }

    void readText(List<Book.Page> pages) {
        submit(() -> {
            StringBuilder all = new StringBuilder();
            int missing = 0;
            File temp = File.createTempFile("read", ".pdf", exports);
            List<String> texts;
            try {
                PdfPages.export(pages, temp);
                texts = Extract.text(temp);
            } finally {
                temp.delete();
            }
            for (String text : texts) {
                if (text.isEmpty()) missing++;
                else all.append(all.length() == 0 ? "" : "\n\n").append(text);
            }
            int without = missing;
            return () -> screen.showText(all.toString(), without);
        });
    }

    void saveText(String text, Uri uri) {
        submit(() -> {
            try (OutputStream out = resolver.openOutputStream(uri, "wt")) {
                if (out == null) throw new IOException("The file provider is unavailable.");
                out.write(text.getBytes(StandardCharsets.UTF_8));
            }
            return () -> screen.message("Text saved");
        });
    }

    /** One JPEG per page, at about 200 dpi. */
    void toImages(List<Book.Page> pages) {
        cancelled = false;
        submit(() -> {
            List<File> files = new ArrayList<>();
            List<String> names = new ArrayList<>();
            for (int i = 0; i < pages.size() && !cancelled; i++) {
                progress("Drawing page " + (i + 1) + " of " + pages.size() + "…");
                Bitmap picture = FilesIO.flatten(pages.get(i));
                File file = File.createTempFile("image", ".jpg", exports);
                try (OutputStream out = new FileOutputStream(file)) {
                    picture.compress(Bitmap.CompressFormat.JPEG, 92, out);
                }
                picture.recycle();
                files.add(file);
                names.add("Page " + (i + 1) + ".jpg");
            }
            if (!cancelled) return chooseFolder(files, names);
            for (File file : files) file.delete();
            return () -> screen.message("Cancelled");
        });
    }

    void extractPictures(List<Book.Page> pages) {
        submit(() -> {
            File temp = File.createTempFile("read", ".pdf", exports);
            File pictures = new File(exports, "pictures-" + System.nanoTime());
            pictures.mkdirs();
            List<File> files;
            try {
                PdfPages.export(pages, temp);
                files = Extract.pictures(temp, pictures);
            } finally {
                temp.delete();
            }
            if (files.isEmpty()) return () -> screen.message("No pictures found on these pages.");
            List<String> names = new ArrayList<>();
            for (File file : files) names.add(file.getName());
            return chooseFolder(files, names);
        });
    }

    /** Shows what scan cleanup would do, on a small copy of the page. */
    void preview(ImageView view, Book.Page page, boolean shadows, boolean contrast, boolean mono) {
        Object request = new Object();
        view.setTag(request);
        worker.execute(() -> {
            if (view.getTag() != request) return;
            try {
                Bitmap picture = FilesIO.enhance(FilesIO.render(page, 1000), shadows, contrast, mono);
                main.post(() -> {
                    if (view.getTag() == request) view.setImageBitmap(picture);
                });
            } catch (Exception | OutOfMemoryError error) {
                main.post(() -> view.setImageResource(android.R.drawable.ic_dialog_alert));
            }
        });
    }

    void render(ImageView view, Book.Page page, boolean large) {
        view.setTag(page);
        Bitmap cached = cache.get(page);
        view.setImageBitmap(cached);
        if (!large && cached != null) return;
        worker.execute(() -> {
            if (view.getTag() != page) return;
            try {
                Bitmap bitmap = FilesIO.render(page, large ? 1800 : 420);
                main.post(() -> {
                    if (closed) return;
                    if (!large) cache.put(page, bitmap);
                    if (view.getTag() == page) view.setImageBitmap(bitmap);
                });
            } catch (Exception | OutOfMemoryError error) {
                main.post(() -> {
                    if (view.getTag() == page) {
                        view.setImageResource(android.R.drawable.ic_dialog_alert);
                        view.setContentDescription("Preview unavailable");
                    }
                });
            }
        });
    }
}
