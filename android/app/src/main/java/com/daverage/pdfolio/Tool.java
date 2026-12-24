package com.daverage.pdfolio;

/** Everything the start screen and the Tools sheet offer, in the order shown. */
enum Tool {
    SCAN("Scan", "Camera scan", R.drawable.ic_camera),
    PHOTOS("Scan", "Photos to PDF", R.drawable.ic_photo),
    CLEAN("Scan", "Clean up scan", R.drawable.ic_clean),
    OCR("Scan", "Make searchable", R.drawable.ic_search),
    COMBINE("Organise", "Combine PDFs", R.drawable.ic_combine),
    SPLIT("Organise", "Split", R.drawable.ic_split),
    REORDER("Organise", "Reorder pages", R.drawable.ic_reorder),
    INTERLEAVE("Organise", "Fronts + backs", R.drawable.ic_interleave),
    SIGN("Protect", "Sign", R.drawable.ic_sign),
    REDACT("Protect", "Redact", R.drawable.ic_redact),
    PASSWORD("Protect", "Password", R.drawable.ic_lock),
    SMALLER("Save & share", "Smaller file", R.drawable.ic_smaller),
    IMAGES("Save & share", "PDF to images", R.drawable.ic_images),
    TEXT("Save & share", "Get text", R.drawable.ic_text),
    PICTURES("Save & share", "Get pictures", R.drawable.ic_extract);

    final String group, title;
    final int icon;

    Tool(String group, String title, int icon) {
        this.group = group;
        this.title = title;
        this.icon = icon;
    }
}
