package com.daverage.pdfolio;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.text.TextUtils;
import android.view.DragEvent;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.widget.*;

import com.tom_roush.pdfbox.android.PDFBoxResourceLoader;
import java.util.ArrayList;
import java.util.List;

public final class MainActivity extends Activity {
    private static final int OPEN = 1, SAVE = 2;
    private static final int NAVY = 0xff142641, TEAL = 0xff08786e, MUTED = 0xff51647d;
    private static final int WHITE = Color.WHITE, PALE = 0xffdbf4ef;
    private Workspace work;
    private Book book;
    private GridView grid;
    private FrameLayout canvas;
    private LinearLayout welcome, actions, selection;
    private TextView hint;
    private Button add, undo, count, earlier, later, preview, export;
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
        layout();
        work.attach(this);
        if (fresh && saved == null) {
            Intent intent = getIntent();
            String action = intent.getAction();
            if (Intent.ACTION_VIEW.equals(action) || Intent.ACTION_SEND.equals(action)
                    || Intent.ACTION_SEND_MULTIPLE.equals(action)) receive(intent);
        } else if (fresh) {
            message("The last session ended. Reopen the originals to continue.");
        }
    }

    @Override public Object onRetainNonConfigurationInstance() { return work; }

    @Override protected void onDestroy() {
        if (work.screen == this) work.screen = null;
        if (!isChangingConfigurations()) work.close();
        super.onDestroy();
    }

    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }

    private GradientDrawable panel(int fill, int stroke, int radius) {
        GradientDrawable back = new GradientDrawable();
        back.setColor(fill);
        back.setCornerRadius(dp(radius));
        if (stroke != 0) back.setStroke(dp(2), stroke);
        return back;
    }

    private LinearLayout row(boolean vertical) {
        LinearLayout group = new LinearLayout(this);
        group.setOrientation(vertical ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        group.setGravity(Gravity.CENTER);
        return group;
    }

    private TextView label(String text, int size, int color, boolean bold) {
        TextView v = new TextView(this);
        v.setText(text);
        v.setTextSize(size);
        v.setTextColor(color);
        v.setGravity(Gravity.CENTER);
        if (bold) v.setTypeface(Typeface.DEFAULT_BOLD);
        return v;
    }

    private Button button(String text, int background, int color, Runnable action) {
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

    private void equal(LinearLayout parent, View child) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, -2, 1);
        params.setMargins(dp(2), dp(3), dp(2), dp(3));
        parent.addView(child, params);
    }

    private void layout() {
        LinearLayout root = row(true);
        root.setBackgroundColor(0xfff3f6fa);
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
        TextView brand = label("  PDFolio", 21, WHITE, true);
        brand.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        bar.addView(brand, new LinearLayout.LayoutParams(0, -2, 1));
        undo = button("Undo", NAVY, WHITE, () -> { book.undo(); refresh(); });
        bar.addView(undo, dp(64), dp(48));
        add = button("+ Add", TEAL, WHITE, () -> pick("*/*"));
        bar.addView(add, dp(78), dp(48));
        root.addView(bar, -1, -2);
        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setIndeterminate(true);
        root.addView(progress, -1, dp(5));
        hint = label("", 14, MUTED, false);
        hint.setPadding(dp(10), dp(4), dp(10), dp(9));
        root.addView(hint, -1, -2);

        canvas = new FrameLayout(this);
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
            if (!work.busy) { book.toggle(i); refresh(); }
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
        welcome.setPadding(dp(25), dp(14), dp(25), dp(20));
        scroll.addView(welcome);
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.pdfolio);
        welcome.addView(logo, dp(88), dp(88));
        TextView title = label("Make a PDF", 28, NAVY, true);
        title.setPadding(0, dp(14), 0, dp(6));
        welcome.addView(title);
        TextView intro = label("Combine documents, turn photos into a PDF or save just the pages you need.", 16, MUTED, false);
        intro.setPadding(0, 0, 0, dp(25));
        welcome.addView(intro);
        welcome.addView(button("Choose PDFs", TEAL, WHITE, () -> pick("application/pdf")), -1, dp(54));
        welcome.addView(new Space(this), 1, dp(10));
        welcome.addView(button("Choose photos", PALE, TEAL, () -> pick("image/*")), -1, dp(54));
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
        preview = button("Preview", WHITE, NAVY, this::preview);
        export = button("Save PDF", TEAL, WHITE, this::export);
        equal(bottom, count);
        equal(bottom, preview);
        equal(bottom, export);
        actions.addView(bottom, -1, -2);
        root.addView(actions, -1, -2);
        setContentView(root);
    }

    private void enable(Button button, boolean enabled) {
        button.setEnabled(enabled);
        button.setAlpha(enabled ? 1f : .42f);
    }

    void refresh() {
        boolean empty = book.size() == 0;
        int n = book.count();
        boolean editing = n > 0;
        ((View)welcome.getParent()).setVisibility(empty ? View.VISIBLE : View.GONE);
        grid.setVisibility(empty ? View.GONE : View.VISIBLE);
        actions.setVisibility(empty ? View.GONE : View.VISIBLE);
        selection.setVisibility(editing ? View.VISIBLE : View.GONE);
        progress.setVisibility(work.busy ? View.VISIBLE : View.INVISIBLE);
        add.setVisibility(empty ? View.GONE : View.VISIBLE);
        undo.setVisibility(book.canUndo() ? View.VISIBLE : View.GONE);
        enable(undo, !work.busy);
        enable(add, !work.busy);
        enable(earlier, editing && !book.checked(0));
        enable(later, editing && !book.checked(book.size()-1));
        enable(export, !work.busy);
        hint.setText(work.busy ? "Processing on this device…" : empty ? "" :
            editing ? n + " selected  ·  Hold and drag to move" : "Tap to select  ·  Hold and drag to reorder");
        count.setText(editing ? "Clear (" + n + ")" : book.size() + (book.size() == 1 ? " page" : " pages"));
        count.setClickable(editing);
        tiles.notifyDataSetChanged();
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
            ((TextView)tile.getChildAt(2)).setText(page.name + " · " + (page.index+1));
            tile.setContentDescription("Page " + (i+1) + ", " + page.name + ", original page " + (page.index+1)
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
        if (code == OPEN && status == RESULT_OK && data != null) receive(data);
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

    private void export() {
        boolean partial = book.count() > 0 && book.count() < book.size();
        String[] choices = partial ? new String[]{"All pages (" + book.size() + ")", "Selected pages only (" + book.count() + ")"}
            : new String[]{"All pages (" + book.size() + ")"};
        AlertDialog.Builder builder = new AlertDialog.Builder(this).setTitle("Save a new PDF");
        LinearLayout form = row(true);
        form.setPadding(dp(20), dp(8), dp(20), dp(8));
        RadioGroup scope = new RadioGroup(this);
        for (int i=0; i<choices.length; i++) {
            RadioButton option = new RadioButton(this);
            option.setText(choices[i]);
            option.setId(View.generateViewId());
            scope.addView(option, -1, dp(48));
            option.setChecked(i == (partial ? 1 : 0));
        }
        form.addView(scope, -1, -2);
        CheckBox share = new CheckBox(this);
        share.setText("Share after saving");
        form.addView(share, -1, dp(48));
        TextView notice = label("Saves page content only. Comments, links, bookmarks and accessibility tags are omitted. Originals stay unchanged.", 14, MUTED, false);
        notice.setGravity(Gravity.START);
        form.addView(notice);
        builder.setView(form).setNegativeButton("Cancel", null).setPositiveButton("Choose location",
            (dialog, which) -> work.prepare(partial && ((RadioButton)scope.getChildAt(1)).isChecked(), share.isChecked())).show();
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
            .setMessage("0.1 preview · Free and open source\n\nPDFolio by Andrzej Marczewski\nGNU AGPL v3\n\ngithub.com/daverage/PDFolio\n\nIncludes PdfBox-Android by Tom Roush, based on Apache PDFBox (Apache 2.0), and Bouncy Castle. Licence notices are bundled with the app.")
            .setPositiveButton("Done", null).show();
    }
}
