package com.daverage.pdfolio;

import android.content.ContentResolver;
import android.content.Context;
import android.graphics.Bitmap;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.util.LruCache;
import android.provider.DocumentsContract;
import android.widget.ImageView;

import java.io.File;
import java.io.IOException;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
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
        if (files != null) for (File file : files) file.delete();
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
                if (!errors.isEmpty()) screen.message(errors.size() + " file(s) skipped. " + errors.get(0));
            };
        });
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

    void sign(Book.Page page, Bitmap signature, float[] box) {
        submit(() -> {
            File pdf = File.createTempFile("signed", ".pdf", folder);
            PdfPages.sign(page, signature, box[0], box[1], box[2], box[3], pdf);
            Book.Page signed = new Book.Page(pdf, page.name, 0, 0);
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
            return () -> {
                parts.clear();
                parts.addAll(files);
                partNames.clear();
                partNames.addAll(names);
                screen.folder();
            };
        });
    }

    void writeSplit(Uri tree) {
        if (parts.isEmpty()) {
            screen.message("The split was interrupted. Choose Split again.");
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
                    Uri target = DocumentsContract.createDocument(resolver, directory, "application/pdf", names.get(written));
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
