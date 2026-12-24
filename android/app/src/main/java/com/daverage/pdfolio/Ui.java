package com.daverage.pdfolio;

import android.os.Build;
import android.view.View;
import android.view.WindowInsets;

/** The colours and window handling every screen shares. */
final class Ui {
    static final int NAVY = 0xff142641, TEAL = 0xff08786e, MUTED = 0xff51647d;
    static final int PALE = 0xffdbf4ef, LIGHT = 0xfff3f6fa, DANGER = 0xff972e37, DANGER_PALE = 0xffffeded;

    /**
     * Android 15 draws behind the system bars: keeps a full-screen layout clear of them, with navy
     * behind the white status bar icons. Elsewhere the layout just takes the given background.
     */
    static void fullScreen(View root) {
        root.setBackgroundColor(Build.VERSION.SDK_INT >= 35 ? NAVY : LIGHT);
        if (Build.VERSION.SDK_INT < 35) return;
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            android.graphics.Insets padding =
                insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            v.setPadding(padding.left, padding.top, padding.right, padding.bottom);
            return insets;
        });
    }
}
