package com.daverage.pdfolio;

import android.content.ContentResolver;
import android.content.Context;
import android.graphics.Bitmap;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.util.LruCache;
import android.widget.ImageView;

import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Activity-independent work queue. Only the main thread modifies the arrangement. */
final class Workspace {
    final Book book = new Book();
    private final ContentResolver resolver;
    private final File folder;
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
        File cacheDir = context.getCacheDir();
        folder = new File(cacheDir, "session-" + java.util.UUID.randomUUID());
        folder.mkdir();
        worker.execute(() -> {
            File[] dirs = cacheDir.listFiles();
            if (dirs != null) for (File dir : dirs) {
                if (dir.getName().startsWith("session-") && dir.lastModified() < System.currentTimeMillis() - 86400000L) {
                    clean(dir);
                }
            }
        });
    }

    private static void clean(File dir) {
        File[] files = dir.listFiles();
        if (files != null) for (File file : files) file.delete();
        dir.delete();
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
        worker.execute(() -> clean(folder));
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
                    ? e.getMessage() : "Couldn’t process this document. Try a smaller, unprotected file.";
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
            for (Uri uri : files) {
                try {
                    added.addAll(FilesIO.read(resolver, uri, folder));
                } catch (IOException | RuntimeException e) {
                    errors.add(e instanceof IOException && e.getMessage() != null
                        ? e.getMessage() : "Choose a readable PDF or photo.");
                }
            }
            return () -> {
                book.add(added);
                if (!errors.isEmpty()) screen.message(errors.size() + " file(s) skipped. " + errors.get(0));
            };
        });
    }

    void prepare(boolean selectedOnly, boolean shareAfter) {
        List<Book.Page> pages = book.snapshot(selectedOnly);
        submit(() -> {
            File temp = File.createTempFile("export", ".pdf", folder);
            try {
                PdfPages.export(pages, temp);
            } catch (IOException | RuntimeException e) {
                temp.delete();
                throw e;
            }
            return () -> {
                pending = temp;
                share = shareAfter;
                screen.destination(selectedOnly ? "Extracted pages.pdf" : "PDFolio.pdf");
            };
        });
    }

    void write(Uri uri) {
        File temp = pending;
        pending = null;
        if (temp == null) {
            screen.message("The previous session ended. Please choose the files again.");
            return;
        }
        if (uri == null) { temp.delete(); return; }
        submit(() -> {
            try { FilesIO.save(resolver, temp, uri); }
            finally { temp.delete(); }
            return () -> screen.saved(uri, share);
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
