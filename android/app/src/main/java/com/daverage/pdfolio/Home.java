package com.daverage.pdfolio;

import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.text.TextUtils;
import android.view.Gravity;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.function.Consumer;

/** The tools, grouped by task, as a grid four wide. */
final class Home {
    private static final int COLUMNS = 4;

    static LinearLayout grid(Context context, Consumer<Tool> chosen) {
        float density = context.getResources().getDisplayMetrics().density;
        LinearLayout all = new LinearLayout(context);
        all.setOrientation(LinearLayout.VERTICAL);
        LinearLayout row = null;
        String group = null;
        for (Tool tool : Tool.values()) {
            if (!tool.group.equals(group)) {
                fill(context, row);
                row = null;
                group = tool.group;
                TextView heading = new TextView(context);
                heading.setText(group);
                heading.setTextSize(15);
                heading.setTextColor(Ui.TEAL);
                heading.setTypeface(Typeface.DEFAULT_BOLD);
                heading.setAccessibilityHeading(android.os.Build.VERSION.SDK_INT >= 28);
                heading.setPadding(Math.round(4 * density), Math.round(14 * density), 0, Math.round(4 * density));
                all.addView(heading, -1, -2);
            }
            if (row == null || row.getChildCount() == COLUMNS) {
                row = new LinearLayout(context);
                all.addView(row, new LinearLayout.LayoutParams(-1, -2, 1));
            }
            row.addView(tile(context, tool, chosen, density), cell(density));
        }
        fill(context, row);
        return all;
    }

    private static LinearLayout.LayoutParams cell(float density) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, -1, 1);
        int gap = Math.round(3 * density);
        params.setMargins(gap, gap, gap, gap);
        return params;
    }

    /** Keeps the tiles of a short row the same width as the others. */
    private static void fill(Context context, LinearLayout row) {
        if (row == null) return;
        while (row.getChildCount() < COLUMNS) {
            // Space, not View: a plain view would stretch the row to the whole screen.
            row.addView(new android.widget.Space(context), cell(context.getResources().getDisplayMetrics().density));
        }
    }

    private static LinearLayout tile(Context context, Tool tool, Consumer<Tool> chosen, float density) {
        LinearLayout tile = new LinearLayout(context);
        tile.setOrientation(LinearLayout.VERTICAL);
        tile.setGravity(Gravity.CENTER);
        tile.setMinimumHeight(Math.round(88 * density));
        tile.setPadding(Math.round(2 * density), Math.round(10 * density), Math.round(2 * density),
            Math.round(10 * density));
        GradientDrawable back = new GradientDrawable();
        back.setColor(Color.WHITE);
        back.setCornerRadius(14 * density);
        back.setStroke(Math.round(density), 0xffe0e6ef);
        tile.setBackground(new RippleDrawable(ColorStateList.valueOf(0x3343c6ae), back, null));
        ImageView icon = new ImageView(context);
        icon.setImageResource(tool.icon);
        tile.addView(icon, Math.round(30 * density), Math.round(30 * density));
        TextView title = new TextView(context);
        title.setText(tool.title);
        title.setTextSize(12);
        title.setTextColor(Ui.NAVY);
        title.setGravity(Gravity.CENTER);
        title.setMaxLines(2);
        title.setEllipsize(TextUtils.TruncateAt.END);
        title.setPadding(0, Math.round(6 * density), 0, 0);
        tile.addView(title, -1, -2);
        tile.setFocusable(true);
        tile.setOnClickListener(v -> chosen.accept(tool));
        return tile;
    }
}
