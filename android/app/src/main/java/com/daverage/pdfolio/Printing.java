package com.daverage.pdfolio;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.print.PrintAttributes;
import android.print.PrinterCapabilitiesInfo;
import android.print.PrinterId;
import android.print.PrinterInfo;
import android.printservice.PrintJob;
import android.printservice.PrintService;
import android.printservice.PrinterDiscoverySession;
import android.widget.Toast;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.Collections;
import java.util.List;
import java.util.Locale;

/**
 * Lets any app print to PDFolio. The other app lays the page out; the print job is already a PDF,
 * which waits in the inbox until PDFolio is next opened.
 */
public final class Printing extends PrintService {
    private static final String CHANNEL = "printed";
    private final Handler main = new Handler(Looper.getMainLooper());

    static File inbox(Context context) {
        File inbox = new File(context.getFilesDir(), "printed");
        inbox.mkdirs();
        return inbox;
    }

    /** The job's title as a file name that does not replace one already waiting. */
    static File target(File inbox, String title) {
        String stem = title == null ? "" : title.replaceAll("[\\\\/:*?\"<>|\\p{Cntrl}]", " ").trim();
        if (stem.toLowerCase(Locale.ROOT).endsWith(".pdf")) stem = stem.substring(0, stem.length() - 4);
        if (stem.length() > 60) stem = stem.substring(0, 60);
        if (stem.isEmpty() || stem.startsWith(".")) stem = "Printed";
        File file = new File(inbox, stem + ".pdf");
        for (int n = 2; file.exists(); n++) file = new File(inbox, stem + " " + n + ".pdf");
        return file;
    }

    @Override protected PrinterDiscoverySession onCreatePrinterDiscoverySession() {
        return new PrinterDiscoverySession() {
            @Override public void onStartPrinterDiscovery(List<PrinterId> known) {
                addPrinters(Collections.singletonList(printer(generatePrinterId("pdfolio"))));
            }
            @Override public void onStartPrinterStateTracking(PrinterId id) {
                addPrinters(Collections.singletonList(printer(id)));
            }
            @Override public void onStopPrinterDiscovery() {}
            @Override public void onValidatePrinters(List<PrinterId> ids) {}
            @Override public void onStopPrinterStateTracking(PrinterId id) {}
            @Override public void onDestroy() {}
        };
    }

    private static PrinterInfo printer(PrinterId id) {
        String country = Locale.getDefault().getCountry();
        boolean letter = country.equals("US") || country.equals("CA");
        PrinterCapabilitiesInfo capabilities = new PrinterCapabilitiesInfo.Builder(id)
            .addMediaSize(PrintAttributes.MediaSize.ISO_A4, !letter)
            .addMediaSize(PrintAttributes.MediaSize.NA_LETTER, letter)
            .addMediaSize(PrintAttributes.MediaSize.NA_LEGAL, false)
            .addMediaSize(PrintAttributes.MediaSize.ISO_A3, false)
            .addMediaSize(PrintAttributes.MediaSize.ISO_A5, false)
            .addResolution(new PrintAttributes.Resolution("pdf", "PDF", 300, 300), true)
            .setColorModes(PrintAttributes.COLOR_MODE_COLOR | PrintAttributes.COLOR_MODE_MONOCHROME,
                PrintAttributes.COLOR_MODE_COLOR)
            .setMinMargins(PrintAttributes.Margins.NO_MARGINS)
            .build();
        return new PrinterInfo.Builder(id, "PDFolio", PrinterInfo.STATUS_IDLE)
            .setCapabilities(capabilities).build();
    }

    @Override protected void onPrintJobQueued(PrintJob job) {
        job.start();
        // The job may only be read and updated on the main thread; the copy happens off it.
        ParcelFileDescriptor data = job.getDocument().getData();
        String title = job.getInfo().getLabel();
        new Thread(() -> {
            File saved = save(data, title);
            main.post(() -> {
                if (saved == null) job.fail("PDFolio couldn’t save this. Check free storage.");
                else {
                    job.complete();
                    announce(saved.getName());
                }
            });
        }).start();
    }

    private File save(ParcelFileDescriptor data, String title) {
        if (data == null) return null;
        File part = new File(inbox(this), System.nanoTime() + ".part");
        try (InputStream in = new ParcelFileDescriptor.AutoCloseInputStream(data);
             OutputStream out = new FileOutputStream(part)) {
            byte[] buffer = new byte[65536];
            for (int n; (n = in.read(buffer)) != -1; ) out.write(buffer, 0, n);
        } catch (IOException e) {
            part.delete();
            return null;
        }
        synchronized (Printing.class) {
            File file = target(inbox(this), title);
            return part.renameTo(file) ? file : null;
        }
    }

    /** Android won't let the app open itself from here, so it says where the document went. */
    private void announce(String name) {
        NotificationManager manager = getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel(CHANNEL, "Printed documents",
            NotificationManager.IMPORTANCE_HIGH));
        if (!manager.areNotificationsEnabled()) {
            Toast.makeText(this, "Open PDFolio to see " + name, Toast.LENGTH_LONG).show();
            return;
        }
        PendingIntent open = PendingIntent.getActivity(this, 0,
            new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        manager.notify(name.hashCode(), new Notification.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_text).setContentTitle(name)
            .setContentText("Tap to open in PDFolio")
            .setContentIntent(open).setAutoCancel(true).build());
    }

    @Override protected void onRequestCancelPrintJob(PrintJob job) { job.cancel(); }
}
