package com.daverage.pdfolio;

import static com.daverage.pdfolio.Ui.*;

import android.app.AlertDialog;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.widget.*;

import java.util.ArrayList;
import java.util.List;

/** Saving the arrangement, as one PDF or split into several. */
final class SaveDialogs {
    private final MainActivity app;
    private final Workspace work;
    private final Book book;

    SaveDialogs(MainActivity app, Workspace work) {
        this.app = app;
        this.work = work;
        this.book = work.book;
    }

    void split() {
        if (book.size() < 2) { app.message("Add at least two pages to split."); return; }
        RadioGroup mode = new RadioGroup(app);
        String[] choices = {"Before selected pages", "Every N pages", "Each page as its own file"};
        for (int i = 0; i < choices.length; i++) {
            RadioButton option = new RadioButton(app);
            option.setText(choices[i]);
            option.setId(i + 1);
            mode.addView(option, -1, app.dp(48));
        }
        EditText every = new EditText(app);
        every.setHint("Pages in each file");
        every.setInputType(InputType.TYPE_CLASS_NUMBER);
        every.setText("2");
        EditText name = nameField("Part");
        TextView summary = app.label("", 14, MUTED, false);
        List<Book.Page> pages = book.snapshot(false);
        List<Integer> marks = new ArrayList<>();
        for (int i = 0; i < pages.size(); i++) if (book.checked(i)) marks.add(i);
        List<int[]> ranges = new ArrayList<>();
        Runnable update = () -> {
            int chosen = mode.getCheckedRadioButtonId();
            every.setVisibility(chosen == 2 ? View.VISIBLE : View.GONE);
            int n = 0;
            try { n = Integer.parseInt(every.getText().toString()); }
            catch (NumberFormatException ignored) { /* Empty or too large: no ranges. */ }
            ranges.clear();
            ranges.addAll(chosen == 1 ? Split.before(marks, pages.size())
                : Split.every(chosen == 2 ? n : 1, pages.size()));
            summary.setText(Split.describe(ranges)
                + (chosen == 1 && ranges.size() < 2 ? "\nSelect the pages where new files should start." : "")
                + "\nSplit files are not password protected.");
        };
        mode.setOnCheckedChangeListener((group, id) -> update.run());
        every.addTextChangedListener(new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            public void onTextChanged(CharSequence s, int start, int before, int count) { }
            public void afterTextChanged(android.text.Editable s) { update.run(); }
        });
        // Marking only the first page would not split anything.
        mode.check(Split.before(marks, pages.size()).size() > 1 ? 1 : 3);
        update.run();
        new AlertDialog.Builder(app).setTitle("Split into files").setView(app.padded(mode, every, name, summary))
            .setNegativeButton("Cancel", null).setPositiveButton("Choose folder", (d, which) -> {
                if (ranges.size() < 2) app.message("That would make only one file.");
                else work.prepareSplit(new ArrayList<>(ranges), fileName(name, "Part"));
            }).show();
    }

    private EditText nameField(String name) {
        EditText input = new EditText(app);
        input.setHint("File name");
        input.setSingleLine(true);
        input.setText(name);
        return input;
    }

    private static String fileName(EditText field, String fallback) {
        String name = field.getText().toString().replaceAll("[\\\\/:*?\"<>|]", " ").trim();
        if (name.toLowerCase(java.util.Locale.ROOT).endsWith(".pdf")) name = name.substring(0, name.length() - 4).trim();
        return name.isEmpty() ? fallback : name;
    }

    /** The preset is the start screen tool that led here, if any. */
    void export(Tool preset) {
        boolean partial = book.count() > 0 && book.count() < book.size();
        String[] choices = partial ? new String[]{"All pages (" + book.size() + ")", "Selected pages only (" + book.count() + ")"}
            : new String[]{"All pages (" + book.size() + ")"};
        AlertDialog.Builder builder = new AlertDialog.Builder(app).setTitle(preset == Tool.SMALLER ? "Save a smaller PDF"
            : preset == Tool.PASSWORD ? "Save with a password" : "Save a new PDF");
        RadioGroup scope = new RadioGroup(app);
        for (int i=0; i<choices.length; i++) {
            RadioButton option = new RadioButton(app);
            option.setText(choices[i]);
            option.setId(View.generateViewId());
            scope.addView(option, -1, app.dp(48));
            option.setChecked(i == (partial ? 1 : 0));
        }
        EditText name = nameField("");
        name.setHint(partial ? "File name (Extracted pages)" : "File name (PDFolio)");
        CheckBox smaller = new CheckBox(app);
        smaller.setText("Smaller file (reduces picture quality)");
        smaller.setMinimumHeight(app.dp(48));
        smaller.setChecked(preset == Tool.SMALLER);
        EditText password = app.passwordField(preset == Tool.PASSWORD ? "New password" : "Password (optional)");
        CheckBox share = new CheckBox(app);
        share.setText("Share after saving");
        share.setMinimumHeight(app.dp(48));
        TextView notice = app.label("Saves page content only. Comments, links, bookmarks and accessibility tags are omitted. Originals stay unchanged. Without a password here, the new PDF is not protected.", 14, MUTED, false);
        notice.setGravity(Gravity.START);
        View[] fields = preset == Tool.PASSWORD ? new View[]{password, scope, name, smaller, share, notice}
            : new View[]{scope, name, smaller, password, share, notice};
        builder.setView(app.padded(fields))
            .setNegativeButton("Cancel", null).setPositiveButton("Choose location", (dialog, which) -> {
                boolean selected = partial && ((RadioButton)scope.getChildAt(1)).isChecked();
                work.prepare(selected, fileName(name, selected ? "Extracted pages" : "PDFolio") + ".pdf",
                    smaller.isChecked(), password.getText().toString(), share.isChecked());
            }).show();
    }
}
