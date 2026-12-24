package com.daverage.pdfolio;

import static com.daverage.pdfolio.Ui.*;

import android.app.AlertDialog;
import android.app.Dialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.view.Gravity;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.FrameLayout;
import android.widget.SeekBar;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;

/** The screens belonging to each tool. */
final class ToolDialogs {
    private final MainActivity app;
    private final Workspace work;
    private final Book book;

    ToolDialogs(MainActivity app, Workspace work) {
        this.app = app;
        this.work = work;
        this.book = work.book;
    }

    /** The selected pages, or every page when none are selected. */
    private List<Book.Page> scope() { return book.snapshot(book.count() > 0); }

    private String describe(List<Book.Page> pages) {
        String noun = pages.size() == 1 ? " page" : " pages";
        return (book.count() > 0 ? pages.size() + " selected" : "all " + pages.size()) + noun;
    }

    void clean() {
        List<Book.Page> pages = scope();
        ImageView preview = new ImageView(app);
        preview.setContentDescription("Preview of the cleaned page");
        preview.setAdjustViewBounds(true);
        CheckBox[] options = new CheckBox[3];
        String[] names = {"Remove shadows", "Boost contrast", "Black and white"};
        LinearLayout form = app.row(true);
        form.addView(preview, -1, (int) (app.getResources().getDisplayMetrics().heightPixels * 0.42));
        for (int i = 0; i < names.length; i++) {
            options[i] = new CheckBox(app);
            options[i].setText(names[i]);
            options[i].setMinimumHeight(app.dp(44));
            options[i].setChecked(i < 2);
            form.addView(options[i], -1, -2);
        }
        form.addView(note("Cleans " + describe(pages) + ". Cleaned pages become pictures, so run Make searchable "
            + "afterwards if you need text. Undo brings the originals back."), -1, -2);
        AlertDialog dialog = new AlertDialog.Builder(app).setTitle("Clean up scan").setView(app.padded(form))
            .setNegativeButton("Cancel", null)
            .setPositiveButton("Apply", (d, which) -> work.clean(pages, options[0].isChecked(),
                options[1].isChecked(), options[2].isChecked())).create();
        dialog.show();
        Runnable draw = () -> {
            boolean any = options[0].isChecked() || options[1].isChecked() || options[2].isChecked();
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setEnabled(any);
            work.preview(preview, pages.get(0), options[0].isChecked(), options[1].isChecked(),
                options[2].isChecked());
        };
        for (CheckBox option : options) option.setOnCheckedChangeListener((view, checked) -> draw.run());
        draw.run();
    }

    private Language language() {
        Language saved = Language.of(app.getPreferences(Context.MODE_PRIVATE).getString("ocr", "eng"));
        return saved.installed(app) ? saved : Language.ENGLISH;
    }

    void choose(Language language) {
        app.getPreferences(Context.MODE_PRIVATE).edit().putString("ocr", language.code).apply();
    }

    void recognise() {
        List<Book.Page> pages = scope();
        Language language = language();
        LinearLayout form = app.row(true);
        TextView about = note("Reads the text on " + describe(pages) + " so you can search and copy it. Pages that "
            + "already have text are left alone. It all happens on this phone and can take a few seconds a page."
            + "\n\nRecognition makes mistakes, so check anything important.");
        about.setTextSize(15);
        AlertDialog[] dialog = new AlertDialog[1];
        Button pick = app.button("Language: " + language.name + "  ▾", PALE, TEAL, () -> {
            dialog[0].dismiss();
            languages();
        });
        form.addView(about, -1, -2);
        form.addView(pick, -1, app.dp(52));
        AlertDialog.Builder builder = new AlertDialog.Builder(app).setTitle("Make searchable").setView(app.padded(form))
            .setNegativeButton("Cancel", null)
            .setPositiveButton("Start", (d, which) -> work.recognise(pages, language));
        if (language != Language.ENGLISH) {
            builder.setNeutralButton("Delete language", (d, which) -> {
                language.file(app).delete();
                app.message(language.name + " deleted");
                recognise();
            });
        }
        dialog[0] = builder.show();
    }

    /** English, then what is already downloaded, then the rest. */
    private void languages() {
        List<Language> list = new ArrayList<>();
        list.add(Language.ENGLISH);
        for (Language language : Language.DOWNLOADABLE) if (language.installed(app)) list.add(language);
        for (Language language : Language.DOWNLOADABLE) if (!language.installed(app)) list.add(language);
        String[] names = new String[list.size()];
        for (int i = 0; i < names.length; i++) {
            Language language = list.get(i);
            names[i] = language.installed(app) ? "✓  " + language.name
                : "↓  " + language.name + "  ·  " + language.size();
        }
        new AlertDialog.Builder(app).setTitle("Recognition language")
            .setItems(names, (d, which) -> {
                Language language = list.get(which);
                if (language.installed(app)) {
                    choose(language);
                    recognise();
                } else offer(language);
            })
            .setNegativeButton("Back", (d, which) -> recognise()).show();
    }

    private void offer(Language language) {
        new AlertDialog.Builder(app).setTitle("Download " + language.name + "?")
            .setMessage(language.size() + " from GitHub. Nothing about you or your documents is sent. Once "
                + "downloaded it works offline.")
            .setNegativeButton("Back", (d, which) -> languages())
            .setPositiveButton("Download", (d, which) -> work.download(language)).show();
    }

    void interleave() {
        if (book.size() < 3) {
            app.message("Add all the front pages, then all the back pages.");
            return;
        }
        int fronts = book.fronts();
        CheckBox reversed = new CheckBox(app);
        reversed.setText("Backs are in reverse order (last page first)");
        reversed.setMinimumHeight(app.dp(48));
        reversed.setChecked(true);
        new AlertDialog.Builder(app).setTitle("Combine fronts and backs")
            .setView(app.padded(note("Pages 1–" + fronts + " are the fronts and "
                + (fronts + 1 == book.size() ? "page " + book.size() + " is the back."
                    : "pages " + (fronts + 1) + "–" + book.size() + " the backs.") + " They will alternate: front, back, front, back."), reversed))
            .setNegativeButton("Cancel", null)
            .setPositiveButton("Combine", (d, which) -> {
                book.interleave(reversed.isChecked());
                app.refresh();
            }).show();
    }

    void sign(Book.Page page) {
        Views.Pad pad = new Views.Pad(app);
        FrameLayout frame = new FrameLayout(app);
        frame.setBackgroundColor(MUTED);
        frame.setPadding(app.dp(2), app.dp(2), app.dp(2), app.dp(2));
        frame.addView(pad, -1, app.dp(200));
        AlertDialog dialog = new AlertDialog.Builder(app).setTitle("Draw your signature")
            .setView(app.padded(frame, app.label("A picture of your signature, not a digital certificate.", 13, MUTED, false)))
            .setNegativeButton("Cancel", null).setNeutralButton("Clear", null).setPositiveButton("Next", null).create();
        dialog.show();
        dialog.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener(v -> pad.clear());
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            Bitmap signature = pad.signature();
            if (signature == null) { app.message("Draw your signature first."); return; }
            dialog.dismiss();
            work.openSigning(page, signature);
        });
    }

    /** The page has been drawn; let the signature be dragged onto it. */
    void place(Book.Page page, Bitmap shown, Bitmap signature) {
        Views.Place view = new Views.Place(app, shown, signature);
        SeekBar size = new SeekBar(app);
        size.setMax(70);
        size.setProgress(25);
        size.setContentDescription("Signature size");
        size.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            public void onProgressChanged(SeekBar bar, int value, boolean user) { view.width((value + 10) / 100f); }
            public void onStartTrackingTouch(SeekBar bar) { }
            public void onStopTrackingTouch(SeekBar bar) { }
        });
        LinearLayout form = app.row(true);
        form.addView(view, -1, (int) (app.getResources().getDisplayMetrics().heightPixels * 0.55));
        form.addView(size, -1, app.dp(48));
        new AlertDialog.Builder(app).setTitle("Drag into place").setView(form).setNegativeButton("Cancel", null)
            .setPositiveButton("Add signature", (d, which) -> work.sign(page, signature, view.box())).show();
    }

    void redact(Book.Page page, Bitmap shown) {
        Dialog dialog = new Dialog(app, android.R.style.Theme_Material_Light_NoActionBar);
        LinearLayout root = app.row(true);
        Ui.fullScreen(root);
        TextView title = app.label("Drag to black out · two fingers to zoom", 15, Color.WHITE, true);
        title.setBackgroundColor(NAVY);
        title.setPadding(app.dp(12), app.dp(16), app.dp(12), app.dp(16));
        root.addView(title, -1, -2);
        Button[] buttons = new Button[2];
        Views.Boxes[] view = new Views.Boxes[1];
        Runnable changed = () -> {
            boolean any = !view[0].boxes().isEmpty();
            app.enable(buttons[0], any);
            app.enable(buttons[1], any);
        };
        view[0] = new Views.Boxes(app, shown, changed);
        view[0].setBackgroundColor(MUTED);
        root.addView(view[0], new LinearLayout.LayoutParams(-1, 0, 1));
        TextView warning = note("Removes what is under the boxes from this page. Other copies of it, and your "
            + "original file, are not changed.");
        warning.setBackgroundColor(Color.WHITE);
        warning.setPadding(app.dp(14), app.dp(8), app.dp(14), 0);
        root.addView(warning, -1, -2);
        LinearLayout bar = app.row(false);
        bar.setBackgroundColor(Color.WHITE);
        bar.setPadding(app.dp(8), app.dp(4), app.dp(8), app.dp(8));
        buttons[0] = app.button("Undo box", PALE, TEAL, () -> view[0].undo());
        buttons[1] = app.button("Redact", TEAL, Color.WHITE, () -> {
            dialog.dismiss();
            work.redact(page, view[0].boxes());
        });
        app.equal(bar, app.button("Cancel", Color.WHITE, NAVY, dialog::dismiss));
        app.equal(bar, buttons[0]);
        app.equal(bar, buttons[1]);
        root.addView(bar, -1, -2);
        changed.run();
        dialog.setContentView(root);
        dialog.show();
        dialog.getWindow().setLayout(-1, -1);
    }

    void preview() {
        List<Book.Page> pages = book.snapshot(false);
        int[] position = {book.count() == 0 ? 0 : pages.indexOf(book.snapshot(true).get(0))};
        ImageView image = new ImageView(app);
        AlertDialog dialog = new AlertDialog.Builder(app).setTitle("Preview").setView(image)
            .setNegativeButton("Previous", null).setNeutralButton("Close", null).setPositiveButton("Next", null).create();
        dialog.show();
        dialog.getWindow().setLayout(-1, (int)(app.getResources().getDisplayMetrics().heightPixels * 0.86));
        Button back = dialog.getButton(AlertDialog.BUTTON_NEGATIVE);
        Button next = dialog.getButton(AlertDialog.BUTTON_POSITIVE);
        Runnable draw = () -> {
            int index = position[0];
            dialog.setTitle("Page " + (index + 1) + " of " + pages.size());
            back.setEnabled(index > 0);
            next.setEnabled(index < pages.size()-1);
            work.render(image, pages.get(index), true);
        };
        back.setOnClickListener(v -> { position[0]--; draw.run(); });
        next.setOnClickListener(v -> { position[0]++; draw.run(); });
        dialog.setOnDismissListener(d -> image.setTag(null));
        draw.run();
    }

    void text(String text, int without) {
        if (text.isEmpty()) {
            new AlertDialog.Builder(app).setTitle("No text found")
                .setMessage("These pages look like pictures. Make them searchable first.")
                .setNegativeButton("Close", null)
                .setPositiveButton("Make searchable", (d, which) -> recognise()).show();
            return;
        }
        // A very long TextView stalls the screen; copying and saving still use everything.
        int shown = Math.min(text.length(), 20000);
        TextView body = new TextView(app);
        body.setText(text.substring(0, shown) + (shown < text.length() ? "\n\n… Save to see the rest." : ""));
        body.setTextSize(14);
        body.setTextColor(NAVY);
        body.setTextIsSelectable(true);
        TextView missing = note(without + (without == 1 ? " page has" : " pages have")
            + " no text. Use Make searchable to include " + (without == 1 ? "it." : "them."));
        missing.setVisibility(without > 0 ? TextView.VISIBLE : TextView.GONE);
        new AlertDialog.Builder(app).setTitle("Text").setView(app.padded(missing, body))
            .setNeutralButton("Save .txt", (d, which) -> app.saveText(text))
            .setNegativeButton("Share", (d, which) -> share(text))
            .setPositiveButton("Copy", (d, which) -> copy(text)).show();
    }

    private void copy(String text) {
        // Android rejects very large clipboard and share payloads.
        if (text.length() > 100_000) {
            app.message("Too long to copy. Save it instead.");
            app.saveText(text);
            return;
        }
        ClipboardManager clipboard = (ClipboardManager) app.getSystemService(Context.CLIPBOARD_SERVICE);
        clipboard.setPrimaryClip(ClipData.newPlainText("Text", text));
        app.message("Copied");
    }

    private void share(String text) {
        if (text.length() > 100_000) {
            app.message("Too long to share as text. Save it instead.");
            app.saveText(text);
            return;
        }
        Intent send = new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text);
        app.startActivity(Intent.createChooser(send, "Share text"));
    }

    private TextView note(String text) {
        TextView view = app.label(text, 13, MUTED, false);
        view.setGravity(Gravity.START);
        view.setPadding(0, app.dp(6), 0, app.dp(6));
        return view;
    }
}
