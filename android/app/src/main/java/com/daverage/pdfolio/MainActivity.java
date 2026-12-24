package com.daverage.pdfolio;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.Dialog;
import android.content.ClipData;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.provider.MediaStore;
import android.text.InputType;
import android.text.TextUtils;
import android.view.DragEvent;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.widget.*;

import com.tom_roush.pdfbox.android.PDFBoxResourceLoader;
import java.io.File;
import java.util.ArrayList;
import java.util.List;

public final class MainActivity extends Activity {
    private static final int OPEN = 1, SAVE = 2, SCAN = 3, FOLDER = 4, TEXT = 5;
    private static final int NAVY = 0xff142641, TEAL = 0xff08786e, MUTED = 0xff51647d;
    private static final int WHITE = Color.WHITE, PALE = 0xffdbf4ef, LIGHT = 0xfff3f6fa;
    private Workspace work;
    private Book book;
    private GridView grid;
    private FrameLayout canvas;
    private LinearLayout welcome, actions, selection;
    private TextView hint;
    private Button add, scan, more, undo, count, earlier, later, tools, preview, export, cancel;
    private ToolDialogs dialogs;
    /** A tool waiting for the user to tap the page it applies to. */
    private Tool choosing;
    private String textToSave;
    private TextView brand;
    private boolean asking;
    private Updates updates;
    /** Showing the start screen while pages are still open. */
    private boolean home;
    private Button resume, fresh;
    private ProgressBar progress;
    private final Tiles tiles = new Tiles();
    private View marker;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        PDFBoxResourceLoader.init(this);
        work = (Workspace) getLastNonConfigurationInstance();
        boolean fresh = work == null;
        if (fresh) work = new Workspace(this);
        book = work.book;
        home = saved != null && saved.getBoolean("home");
        dialogs = new ToolDialogs(this, work);
        layout();
        work.attach(this);
        updates = new Updates(this);
        if (saved == null) {
            handle(getIntent());
            updates.startup();
        }
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        handle(intent);
    }

    private void handle(Intent intent) {
        String action = intent.getAction();
        if (Intent.ACTION_VIEW.equals(action) || Intent.ACTION_SEND.equals(action)
                || Intent.ACTION_SEND_MULTIPLE.equals(action)) {
            if (work.busy) message("Still working. Share the file again in a moment.");
            else {
                home = false;
                receive(intent);
            }
        }
    }

    @Override public Object onRetainNonConfigurationInstance() { return work; }

    @Override protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        state.putBoolean("home", home);
    }

    /** Back goes to the start screen first, then leaves the app. */
    @SuppressWarnings("deprecation")
    @Override public void onBackPressed() {
        if (choosing != null) {
            choosing = null;
            refresh();
        } else if (!home && book.size() > 0) showHome(true);
        else super.onBackPressed();
    }

    private void showHome(boolean show) {
        home = show;
        choosing = null;
        refresh();
    }

    @Override protected void onDestroy() {
        updates.close();
        if (work.screen == this) work.screen = null;
        if (!isChangingConfigurations()) work.close();
        super.onDestroy();
    }

    int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }

    private GradientDrawable panel(int fill, int stroke, int radius) {
        GradientDrawable back = new GradientDrawable();
        back.setColor(fill);
        back.setCornerRadius(dp(radius));
        if (stroke != 0) back.setStroke(dp(2), stroke);
        return back;
    }

    LinearLayout row(boolean vertical) {
        LinearLayout group = new LinearLayout(this);
        group.setOrientation(vertical ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        group.setGravity(Gravity.CENTER);
        return group;
    }

    TextView label(String text, int size, int color, boolean bold) {
        TextView v = new TextView(this);
        v.setText(text);
        v.setTextSize(size);
        v.setTextColor(color);
        v.setGravity(Gravity.CENTER);
        if (bold) v.setTypeface(Typeface.DEFAULT_BOLD);
        return v;
    }

    Button button(String text, int background, int color, Runnable action) {
        Button b = new Button(this);
        b.setAllCaps(false);
        b.setText(text);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setTextSize(14);
        b.setMinWidth(0);
        b.setMinimumWidth(0);
        b.setMinimumHeight(dp(48));
        b.setPadding(dp(6), 0, dp(6), 0);
        b.setTextColor(color);
        b.setBackground(new android.graphics.drawable.RippleDrawable(
            android.content.res.ColorStateList.valueOf(0x3343c6ae), panel(background, 0, 12), null));
        b.setOnClickListener(v -> { if (!work.busy) action.run(); });
        return b;
    }

    void equal(LinearLayout parent, View child) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, -2, 1);
        params.setMargins(dp(2), dp(3), dp(2), dp(3));
        parent.addView(child, params);
    }

    private void layout() {
        LinearLayout root = row(true);
        // Android 15 draws behind the status bar, so its white icons need the navy behind them.
        root.setBackgroundColor(android.os.Build.VERSION.SDK_INT >= 35 ? NAVY : LIGHT);
        if (android.os.Build.VERSION.SDK_INT >= 35) {
            root.setOnApplyWindowInsetsListener((v, insets) -> {
                android.graphics.Insets padding = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                v.setPadding(padding.left, padding.top, padding.right, padding.bottom);
                return insets;
            });
        }
        LinearLayout bar = row(false);
        bar.setPadding(dp(12), dp(8), dp(12), dp(8));
        bar.setBackgroundColor(NAVY);
        ImageView icon = new ImageView(this);
        icon.setImageResource(R.drawable.pdfolio);
        bar.addView(icon, dp(36), dp(36));
        icon.setContentDescription("Start screen");
        icon.setOnClickListener(v -> { if (!work.busy) showHome(true); });
        brand = label("  PDFolio", 21, WHITE, true);
        brand.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        bar.addView(brand, new LinearLayout.LayoutParams(0, -2, 1));
        undo = button("Undo", NAVY, WHITE, () -> { book.undo(); refresh(); });
        bar.addView(undo, dp(64), dp(48));
        scan = button("Scan", NAVY, WHITE, this::scan);
        bar.addView(scan, dp(60), dp(48));
        add = button("+ Add", TEAL, WHITE, () -> pick("*/*"));
        bar.addView(add, dp(72), dp(48));
        more = button("⋮", NAVY, WHITE, this::menu);
        more.setTextSize(22);
        more.setContentDescription("More tools");
        bar.addView(more, dp(44), dp(48));
        root.addView(bar, -1, -2);
        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setIndeterminate(true);
        progress.setBackgroundColor(LIGHT);
        root.addView(progress, -1, dp(5));
        hint = label("", 14, MUTED, false);
        hint.setPadding(dp(10), dp(4), dp(10), dp(9));
        hint.setBackgroundColor(LIGHT);
        LinearLayout notice = row(false);
        notice.setBackgroundColor(LIGHT);
        notice.addView(hint, new LinearLayout.LayoutParams(0, -2, 1));
        // Not the usual button helper: this one must work while a job is running.
        cancel = button("Cancel", LIGHT, TEAL, () -> { });
        cancel.setOnClickListener(v -> {
            if (work.busy) work.cancelled = true;
            else {
                choosing = null;
                refresh();
            }
        });
        notice.addView(cancel, dp(84), dp(48));
        root.addView(notice, -1, -2);

        canvas = new FrameLayout(this);
        canvas.setBackgroundColor(LIGHT);
        root.addView(canvas, new LinearLayout.LayoutParams(-1, 0, 1));
        grid = new GridView(this);
        grid.setColumnWidth(dp(142));
        grid.setNumColumns(GridView.AUTO_FIT);
        grid.setStretchMode(GridView.STRETCH_COLUMN_WIDTH);
        grid.setHorizontalSpacing(dp(10));
        grid.setVerticalSpacing(dp(10));
        grid.setPadding(dp(14), dp(6), dp(14), dp(12));
        grid.setAdapter(tiles);
        grid.setOnItemClickListener((parent, view, i, id) -> {
            if (work.busy) return;
            if (choosing != null) {
                Tool tool = choosing;
                choosing = null;
                refresh();
                onPage(tool, book.get(i));
            } else {
                book.toggle(i);
                refresh();
            }
        });
        grid.setOnItemLongClickListener((parent, view, i, id) -> {
            if (work.busy) return false;
            return view.startDragAndDrop(ClipData.newPlainText("Page", ""), new View.DragShadowBuilder(view), book.get(i), 0);
        });
        grid.setOnDragListener(this::drag);
        canvas.addView(grid);
        marker = new View(this);
        marker.setBackgroundColor(TEAL);
        marker.setVisibility(View.GONE);
        canvas.addView(marker, new FrameLayout.LayoutParams(dp(4), dp(190)));

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        welcome = row(true);
        welcome.setPadding(dp(14), dp(8), dp(14), dp(20));
        welcome.setGravity(Gravity.CENTER_HORIZONTAL);
        scroll.addView(welcome);
        resume = button("", NAVY, WHITE, () -> showHome(false));
        LinearLayout.LayoutParams gap = new LinearLayout.LayoutParams(-1, dp(52));
        gap.setMargins(dp(4), dp(6), dp(4), dp(8));
        welcome.addView(resume, gap);
        fresh = button("Start a new PDF", 0xffffeded, 0xff972e37, this::startOver);
        LinearLayout.LayoutParams below = new LinearLayout.LayoutParams(-1, dp(52));
        below.setMargins(dp(4), 0, dp(4), dp(8));
        welcome.addView(fresh, below);
        LinearLayout.LayoutParams wide = new LinearLayout.LayoutParams(-1, dp(56));
        wide.setMargins(dp(4), dp(6), dp(4), 0);
        welcome.addView(button("Open PDFs or photos", TEAL, WHITE, () -> pick("*/*")), wide);
        welcome.addView(Home.grid(this, tool -> { if (!work.busy) run(tool); }), -1, -2);
        TextView privacy = label("Processed on this device  ·  No account", 13, MUTED, false);
        privacy.setPadding(0, dp(20), 0, dp(6));
        welcome.addView(privacy);
        welcome.addView(button("About PDFolio", 0x00000000, TEAL, this::about));
        canvas.addView(scroll);

        actions = row(true);
        actions.setPadding(dp(8), dp(4), dp(8), dp(8));
        actions.setBackgroundColor(WHITE);
        selection = row(false);
        earlier = button("Earlier", PALE, TEAL, () -> { book.nudge(-1); refresh(); });
        later = button("Later", PALE, TEAL, () -> { book.nudge(1); refresh(); });
        equal(selection, earlier);
        equal(selection, later);
        equal(selection, button("Rotate", PALE, TEAL, () -> { book.rotate(); refresh(); }));
        equal(selection, button("Remove", 0xffffeded, 0xff972e37, () -> { book.remove(); refresh(); }));
        actions.addView(selection, -1, -2);
        LinearLayout bottom = row(false);
        count = button("", WHITE, TEAL, () -> { book.deselect(); refresh(); });
        tools = button("Tools", PALE, TEAL, this::toolSheet);
        preview = button("Preview", WHITE, NAVY, this::preview);
        export = button("Save PDF", TEAL, WHITE, this::export);
        equal(bottom, count);
        equal(bottom, tools);
        equal(bottom, preview);
        equal(bottom, export);
        actions.addView(bottom, -1, -2);
        root.addView(actions, -1, -2);
        setContentView(root);
    }

    void enable(Button button, boolean enabled) {
        button.setEnabled(enabled);
        button.setAlpha(enabled ? 1f : .42f);
    }

    void refresh() {
        if (book.size() == 0) home = false;
        boolean empty = book.size() == 0 || home;
        resume.setVisibility(home ? View.VISIBLE : View.GONE);
        fresh.setVisibility(home ? View.VISIBLE : View.GONE);
        resume.setText("Back to your " + (book.size() == 1 ? "page" : book.size() + " pages"));
        int n = book.count();
        boolean editing = n > 0;
        ((View)welcome.getParent()).setVisibility(empty ? View.VISIBLE : View.GONE);
        grid.setVisibility(empty ? View.GONE : View.VISIBLE);
        actions.setVisibility(empty ? View.GONE : View.VISIBLE);
        selection.setVisibility(editing ? View.VISIBLE : View.GONE);
        progress.setVisibility(work.busy ? View.VISIBLE : empty ? View.GONE : View.INVISIBLE);
        ((View) hint.getParent()).setVisibility(empty && !work.busy ? View.GONE : View.VISIBLE);
        add.setVisibility(empty ? View.GONE : View.VISIBLE);
        scan.setVisibility(empty ? View.GONE : View.VISIBLE);
        more.setVisibility(empty ? View.GONE : View.VISIBLE);
        brand.setText(empty ? "  PDFolio" : "");
        enable(scan, !work.busy);
        enable(more, !work.busy);
        undo.setVisibility(book.canUndo() && !home ? View.VISIBLE : View.GONE);
        enable(undo, !work.busy);
        enable(add, !work.busy);
        enable(earlier, editing && !book.checked(0));
        enable(later, editing && !book.checked(book.size()-1));
        enable(export, !work.busy);
        if (book.size() == 0) choosing = null;
        cancel.setVisibility(work.busy && work.status != null || choosing != null ? View.VISIBLE : View.GONE);
        hint.setText(work.busy ? (work.status != null ? work.status : "Processing on this device…")
            : choosing != null ? "Tap the page to " + (choosing == Tool.SIGN ? "sign" : "redact") : empty ? "" :
            editing ? n + " selected  ·  Hold and drag to move" : "Tap to select  ·  Hold and drag to reorder");
        count.setText(editing ? "Clear (" + n + ")" : book.size() + (book.size() == 1 ? " page" : " pages"));
        count.setClickable(editing);
        tiles.notifyDataSetChanged();
        if (!work.busy) {
            work.persist();
            askPassword();
            runNext();
        }
    }

    private void askPassword() {
        if (asking || work.locked.isEmpty() || isFinishing()) return;
        asking = true;
        FilesIO.NeedsPassword source = work.locked.poll();
        EditText input = passwordField("Password");
        boolean[] opened = {false};
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle(source.name + " is locked").setView(padded(input))
            .setNegativeButton("Skip", null)
            .setPositiveButton("Open", (d, which) -> opened[0] = true).create();
        dialog.setOnDismissListener(d -> {
            asking = false;
            if (opened[0]) work.unlock(source, input.getText().toString());
            else {
                source.file.delete();
                if (book.size() == 0 && work.locked.isEmpty()) work.next = null;
                askPassword();
                runNext();
            }
        });
        dialog.show();
    }

    /** Runs the tool chosen before its files were picked, once they have all arrived. */
    private void runNext() {
        if (work.next == null || work.busy || asking || !work.locked.isEmpty() || book.size() == 0) return;
        Tool tool = work.next;
        work.next = null;
        grid.post(() -> run(tool));
    }

    private void run(Tool tool) {
        choosing = null;
        work.next = null;
        if (tool == Tool.SCAN) scan();
        else if (tool == Tool.PHOTOS) pick("image/*");
        else if (tool == Tool.COMBINE) pick("application/pdf");
        else if (book.size() == 0) {
            work.next = tool;
            pick("*/*");
        } else {
            showHome(false);
            start(tool);
        }
    }

    private void start(Tool tool) {
        switch (tool) {
            case CLEAN: dialogs.clean(); break;
            case OCR: dialogs.recognise(); break;
            case SPLIT: split(); break;
            case REORDER: message("Hold a page and drag it, or select pages and use Earlier and Later."); break;
            case INTERLEAVE: dialogs.interleave(); break;
            case PASSWORD:
            case SMALLER: export(tool); break;
            case IMAGES: work.toImages(scope()); break;
            case TEXT: work.readText(scope()); break;
            case PICTURES: work.extractPictures(scope()); break;
            case SIGN:
            case REDACT:
                if (book.count() == 1) onPage(tool, book.snapshot(true).get(0));
                else if (book.size() == 1) onPage(tool, book.get(0));
                else {
                    choosing = tool;
                    refresh();
                }
                break;
            default: throw new IllegalStateException(tool.name());
        }
    }

    private List<Book.Page> scope() { return book.snapshot(book.count() > 0); }

    private void onPage(Tool tool, Book.Page page) {
        if (tool == Tool.SIGN) sign(page);
        else dialogs.redact(page);
    }

    private void toolSheet() {
        Dialog sheet = new Dialog(this, android.R.style.Theme_Material_Light_Dialog_NoActionBar);
        LinearLayout form = row(true);
        form.setPadding(dp(10), 0, dp(10), dp(12));
        TextView applies = label(book.count() > 0 ? "Page tools apply to the " + book.count() + " selected"
            : "Page tools apply to all pages. Select some to limit them.", 13, MUTED, false);
        applies.setPadding(0, dp(14), 0, 0);
        form.addView(applies, -1, -2);
        form.addView(Home.grid(this, tool -> {
            sheet.dismiss();
            run(tool);
        }), -1, -2);
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(LIGHT);
        scroll.addView(form);
        sheet.setContentView(scroll);
        sheet.show();
        android.view.Window window = sheet.getWindow();
        window.setGravity(Gravity.BOTTOM);
        window.setLayout(-1, (int) (getResources().getDisplayMetrics().heightPixels * 0.78));
    }

    void showText(String text, int without) { dialogs.text(text, without); }

    /** A language arrived: choose it and return to the recognition screen. */
    void downloaded(Language language) {
        dialogs.choose(language);
        if (book.size() > 0 && !home) grid.post(dialogs::recognise);
        else message(language.name + " is ready");
    }

    void saveText(String text) {
        textToSave = text;
        startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
            .setType("text/plain").putExtra(Intent.EXTRA_TITLE, "PDFolio text.txt"), TEXT);
    }

    private EditText passwordField(String hint) {
        EditText input = new EditText(this);
        input.setHint(hint);
        input.setSingleLine(true);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        return input;
    }

    private EditText nameField(String name) {
        EditText input = new EditText(this);
        input.setHint("File name");
        input.setSingleLine(true);
        input.setText(name);
        return input;
    }

    View padded(View... children) {
        LinearLayout form = row(true);
        form.setPadding(dp(20), dp(8), dp(20), dp(8));
        for (View child : children) form.addView(child, -1, -2);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(form);
        return scroll;
    }

    private static String fileName(EditText field, String fallback) {
        String name = field.getText().toString().replaceAll("[\\\\/:*?\"<>|]", " ").trim();
        if (name.toLowerCase(java.util.Locale.ROOT).endsWith(".pdf")) name = name.substring(0, name.length() - 4).trim();
        return name.isEmpty() ? fallback : name;
    }

    private void menu() {
        PopupMenu menu = new PopupMenu(this, more);
        String[] items = {"Duplicate selected", "Insert blank page", "Start over", "Check for updates", "About", "Start screen"};
        // The start screen leads the menu; ids stay with their actions.
        for (int i = 0; i < items.length; i++) menu.getMenu().add(0, i, i == items.length - 1 ? 0 : i + 1, items[i]);
        menu.getMenu().findItem(0).setEnabled(book.count() > 0);
        menu.setOnMenuItemClickListener(item -> {
            if (work.busy) return true;
            switch (item.getItemId()) {
                case 0: book.duplicate(); refresh(); break;
                case 1: work.blank(); break;
                case 2: startOver(); break;
                case 3: updates.check(true); break;
                case 5: showHome(true); break;
                default: about();
            }
            return true;
        });
        menu.show();
    }

    private void startOver() {
        new AlertDialog.Builder(this).setTitle("Start over?")
            .setMessage("Removes all pages from PDFolio. Your original files are not changed.")
            .setNegativeButton("Cancel", null)
            .setPositiveButton("Start over", (d, which) -> { work.startOver(); refresh(); }).show();
    }

    private void scan() {
        Intent camera = new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, Captures.URI)
            .addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
        camera.setClipData(ClipData.newRawUri("Photo", Captures.URI));
        Captures.file(this).delete();
        try { startActivityForResult(camera, SCAN); }
        catch (RuntimeException e) { message("No camera app is available."); }
    }

    void crop(Bitmap photo) {
        Views.Crop view = new Views.Crop(this, photo);
        view.setMinimumHeight((int) (getResources().getDisplayMetrics().heightPixels * 0.6));
        new AlertDialog.Builder(this).setTitle("Drag the corners to the page").setView(view).setCancelable(false)
            .setNegativeButton("Discard", null)
            .setNeutralButton("Retake", (d, which) -> scan())
            .setPositiveButton("Add page", (d, which) -> work.addScan(photo, view.corners())).show();
    }

    private void sign(Book.Page page) {
        Views.Pad pad = new Views.Pad(this);
        FrameLayout frame = new FrameLayout(this);
        frame.setBackgroundColor(MUTED);
        frame.setPadding(dp(2), dp(2), dp(2), dp(2));
        frame.addView(pad, -1, dp(200));
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("Draw your signature")
            .setView(padded(frame, label("A picture of your signature, not a digital certificate.", 13, MUTED, false)))
            .setNegativeButton("Cancel", null).setNeutralButton("Clear", null).setPositiveButton("Next", null).create();
        dialog.show();
        dialog.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener(v -> pad.clear());
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            Bitmap signature = pad.signature();
            if (signature == null) { message("Draw your signature first."); return; }
            dialog.dismiss();
            place(page, signature);
        });
    }

    private void place(Book.Page page, Bitmap signature) {
        Bitmap shown;
        try { shown = FilesIO.render(page, 1400); }
        catch (java.io.IOException | RuntimeException e) { message("Couldn’t open this page."); return; }
        Views.Place view = new Views.Place(this, shown, signature);
        SeekBar size = new SeekBar(this);
        size.setMax(70);
        size.setProgress(25);
        size.setContentDescription("Signature size");
        size.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            public void onProgressChanged(SeekBar bar, int value, boolean user) { view.width((value + 10) / 100f); }
            public void onStartTrackingTouch(SeekBar bar) { }
            public void onStopTrackingTouch(SeekBar bar) { }
        });
        LinearLayout form = row(true);
        form.addView(view, -1, (int) (getResources().getDisplayMetrics().heightPixels * 0.55));
        form.addView(size, -1, dp(48));
        new AlertDialog.Builder(this).setTitle("Drag into place").setView(form).setNegativeButton("Cancel", null)
            .setPositiveButton("Add signature", (d, which) -> work.sign(page, signature, view.box())).show();
    }

    private void split() {
        if (book.size() < 2) { message("Add at least two pages to split."); return; }
        RadioGroup mode = new RadioGroup(this);
        String[] choices = {"Before selected pages", "Every N pages", "Each page as its own file"};
        for (int i = 0; i < choices.length; i++) {
            RadioButton option = new RadioButton(this);
            option.setText(choices[i]);
            option.setId(i + 1);
            mode.addView(option, -1, dp(48));
        }
        EditText every = new EditText(this);
        every.setHint("Pages in each file");
        every.setInputType(InputType.TYPE_CLASS_NUMBER);
        every.setText("2");
        EditText name = nameField("Part");
        TextView summary = label("", 14, MUTED, false);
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
        new AlertDialog.Builder(this).setTitle("Split into files").setView(padded(mode, every, name, summary))
            .setNegativeButton("Cancel", null).setPositiveButton("Choose folder", (d, which) -> {
                if (ranges.size() < 2) message("That would make only one file.");
                else work.prepareSplit(new ArrayList<>(ranges), fileName(name, "Part"));
            }).show();
    }

    void folder() {
        startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE), FOLDER);
    }

    private boolean drag(View v, DragEvent event) {
        if (!(event.getLocalState() instanceof Book.Page)) return false;
        int action = event.getAction();
        if (action == DragEvent.ACTION_DRAG_ENDED || action == DragEvent.ACTION_DRAG_EXITED) {
            marker.setVisibility(View.GONE);
            return true;
        }
        if (action != DragEvent.ACTION_DROP && action != DragEvent.ACTION_DRAG_LOCATION) return true;
        int x = (int) event.getX(), y = (int) event.getY();
        if (grid.getChildCount() == 0) return false;
        int nearest = 0, distance = Integer.MAX_VALUE;
        for (int j=0; j<grid.getChildCount(); j++) {
            View cell = grid.getChildAt(j);
            int dx = Math.abs(x - cell.getLeft() - cell.getWidth()/2);
            int dy = Math.max(0, Math.abs(y - cell.getTop() - cell.getHeight()/2) - cell.getHeight()/2);
            int score = dx + dy * 8;
            if (score < distance) { nearest=j; distance=score; }
        }
        View tile = grid.getChildAt(nearest);
        boolean after = x > tile.getLeft() + tile.getWidth()/2 || y > tile.getBottom() + dp(8);
        marker.setX(after ? tile.getRight()+dp(3) : tile.getLeft()-dp(7));
        marker.setY(tile.getTop());
        marker.setVisibility(View.VISIBLE);
        if (action == DragEvent.ACTION_DROP) {
            int from = book.snapshot(false).indexOf(event.getLocalState());
            book.move(from, grid.getFirstVisiblePosition()+nearest+(after ? 1 : 0));
            refresh();
        } else if (y < dp(42) || y > grid.getHeight()-dp(42)) {
            grid.smoothScrollBy(y < dp(42) ? -dp(72) : dp(72), 140);
        }
        return true;
    }

    private final class Tiles extends BaseAdapter {
        public int getCount() { return book.size(); }
        public Book.Page getItem(int position) { return book.get(position); }
        public long getItemId(int position) { return position; }
        public View getView(int i, View recycled, ViewGroup parent) {
            LinearLayout tile = (LinearLayout)recycled;
            if (tile == null) {
                tile = row(true);
                tile.setLayoutParams(new AbsListView.LayoutParams(-1, dp(190)));
                tile.setPadding(dp(8), dp(8), dp(8), dp(8));
                tile.addView(new ImageView(MainActivity.this), new LinearLayout.LayoutParams(-1, 0, 1));
                tile.addView(label("", 14, NAVY, true), -1, dp(25));
                TextView file = label("", 12, MUTED, false);
                file.setSingleLine(true);
                file.setEllipsize(TextUtils.TruncateAt.MIDDLE);
                tile.addView(file, -1, -2);
            }
            Book.Page page = book.get(i);
            boolean checked = book.checked(i);
            tile.setBackground(panel(checked ? PALE : WHITE, checked ? TEAL : 0, 14));
            work.render((ImageView)tile.getChildAt(0), page, false);
            ((TextView)tile.getChildAt(1)).setText((checked ? "✓  " : "") + "Page " + (i+1));
            ((TextView)tile.getChildAt(2)).setText(page.name + " · " + (page.shown+1));
            tile.setContentDescription("Page " + (i+1) + ", " + page.name + ", original page " + (page.shown+1)
                + (checked ? ", selected" : ", tap to select"));
            return tile;
        }
    }

    private void pick(String mime) {
        Intent open = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
            .setType(mime).putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        if (mime.equals("*/*")) open.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"application/pdf", "image/*"});
        startActivityForResult(open, OPEN);
    }

    @SuppressWarnings("deprecation")
    private void receive(Intent data) {
        ArrayList<Uri> files = new ArrayList<>();
        ClipData clip = data.getClipData();
        if (clip != null) {
            for (int i=0; i<clip.getItemCount(); i++) {
                Uri uri = clip.getItemAt(i).getUri();
                if (uri != null) files.add(uri);
            }
        }
        if (files.isEmpty() && data.getData() != null) files.add(data.getData());
        if (files.isEmpty() && Intent.ACTION_SEND_MULTIPLE.equals(data.getAction())) {
            ArrayList<Uri> items = data.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
            if (items != null) files.addAll(items);
        } else if (files.isEmpty() && Intent.ACTION_SEND.equals(data.getAction())) {
            Uri stream = data.getParcelableExtra(Intent.EXTRA_STREAM);
            if (stream != null) files.add(stream);
        }
        if (files.isEmpty()) message("Choose a PDF or image from Files.");
        else work.add(files);
    }

    @Override protected void onActivityResult(int code, int status, Intent data) {
        super.onActivityResult(code, status, data);
        if (code == SAVE) work.write(status == RESULT_OK && data != null ? data.getData() : null);
        if (code == OPEN) {
            if (status == RESULT_OK && data != null) {
                home = false;
                receive(data);
            } else work.next = null;
        }
        if (code == TEXT && status == RESULT_OK && data != null && textToSave != null) {
            work.saveText(textToSave, data.getData());
            textToSave = null;
        }
        if (code == FOLDER) work.writeFolder(status == RESULT_OK && data != null ? data.getData() : null);
        if (code == SCAN && status == RESULT_OK) {
            home = false;
            work.openCapture(Captures.file(this));
        }
    }

    private void preview() {
        List<Book.Page> pages = book.snapshot(false);
        int[] position = {book.count() == 0 ? 0 : pages.indexOf(book.snapshot(true).get(0))};
        ImageView image = new ImageView(this);
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("Preview").setView(image)
            .setNegativeButton("Previous", null).setNeutralButton("Close", null).setPositiveButton("Next", null).create();
        dialog.show();
        dialog.getWindow().setLayout(-1, (int)(getResources().getDisplayMetrics().heightPixels * 0.86));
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

    private void export() { export(null); }

    /** The preset is the start screen tool that led here, if any. */
    private void export(Tool preset) {
        boolean partial = book.count() > 0 && book.count() < book.size();
        String[] choices = partial ? new String[]{"All pages (" + book.size() + ")", "Selected pages only (" + book.count() + ")"}
            : new String[]{"All pages (" + book.size() + ")"};
        AlertDialog.Builder builder = new AlertDialog.Builder(this).setTitle(preset == Tool.SMALLER ? "Save a smaller PDF"
            : preset == Tool.PASSWORD ? "Save with a password" : "Save a new PDF");
        RadioGroup scope = new RadioGroup(this);
        for (int i=0; i<choices.length; i++) {
            RadioButton option = new RadioButton(this);
            option.setText(choices[i]);
            option.setId(View.generateViewId());
            scope.addView(option, -1, dp(48));
            option.setChecked(i == (partial ? 1 : 0));
        }
        EditText name = nameField("");
        name.setHint(partial ? "File name (Extracted pages)" : "File name (PDFolio)");
        CheckBox smaller = new CheckBox(this);
        smaller.setText("Smaller file (reduces picture quality)");
        smaller.setMinimumHeight(dp(48));
        smaller.setChecked(preset == Tool.SMALLER);
        EditText password = passwordField(preset == Tool.PASSWORD ? "New password" : "Password (optional)");
        CheckBox share = new CheckBox(this);
        share.setText("Share after saving");
        share.setMinimumHeight(dp(48));
        TextView notice = label("Saves page content only. Comments, links, bookmarks and accessibility tags are omitted. Originals stay unchanged. Without a password here, the new PDF is not protected.", 14, MUTED, false);
        notice.setGravity(Gravity.START);
        View[] fields = preset == Tool.PASSWORD ? new View[]{password, scope, name, smaller, share, notice}
            : new View[]{scope, name, smaller, password, share, notice};
        builder.setView(padded(fields))
            .setNegativeButton("Cancel", null).setPositiveButton("Choose location", (dialog, which) -> {
                boolean selected = partial && ((RadioButton)scope.getChildAt(1)).isChecked();
                work.prepare(selected, fileName(name, selected ? "Extracted pages" : "PDFolio") + ".pdf",
                    smaller.isChecked(), password.getText().toString(), share.isChecked());
            }).show();
    }

    void destination(String name) {
        Intent save = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
            .setType("application/pdf").putExtra(Intent.EXTRA_TITLE, name);
        startActivityForResult(save, SAVE);
    }

    void saved(Uri uri, boolean share) {
        message("PDF saved");
        if (share) {
            Intent send = new Intent(Intent.ACTION_SEND).setType("application/pdf")
                .putExtra(Intent.EXTRA_STREAM, uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            send.setClipData(ClipData.newUri(getContentResolver(), "PDF", uri));
            try { startActivity(Intent.createChooser(send, "Share PDF")); }
            catch (RuntimeException e) { message("Saved. Share this document from Files."); }
        }
    }

    void message(String text) {
        Toast.makeText(this, text, Toast.LENGTH_LONG).show();
    }

    private void about() {
        new AlertDialog.Builder(this).setTitle("PDFolio for Android")
            .setMessage("Version " + updates.version() + " preview · Free and open source\n\nPDFolio by Andrzej Marczewski\nGNU AGPL v3\n\ngithub.com/daverage/PDFolio\n\nIncludes PdfBox-Android by Tom Roush, based on Apache PDFBox (Apache 2.0), Bouncy Castle, and Tesseract4Android with Tesseract, Leptonica and English data. Licence notices are bundled with the app.")
            .setNeutralButton("Check for updates", (d, which) -> updates.check(true))
            .setNegativeButton(updates.automatic() ? "Stop auto-check" : "Auto-check daily",
                (d, which) -> updates.automatic(!updates.automatic()))
            .setPositiveButton("Done", null).show();
    }
}
