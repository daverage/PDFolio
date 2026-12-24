package com.daverage.pdfolio;

/** Scan cleanup on ARGB pixels, ported from the desktop's restore() in vision.py. */
final class Enhance {
    private static final int SHRINK = 12;

    static void apply(int[] pixels, int width, int height, boolean shadows, boolean contrast, boolean mono) {
        if (shadows) shadows(pixels, width, height);
        if (contrast) contrast(pixels);
        if (mono) mono(pixels, width, height);
    }

    private static int gray(int c) {
        return (((c >> 16) & 255) * 77 + ((c >> 8) & 255) * 150 + (c & 255) * 29) >> 8;
    }

    /** Estimates the paper behind the ink from a small copy, then divides it out. */
    private static void shadows(int[] pixels, int width, int height) {
        int w = Math.max(1, width / SHRINK), h = Math.max(1, height / SHRINK);
        for (int shift = 16; shift >= 0; shift -= 8) {
            float[] small = new float[w * h];
            int[] count = new int[w * h];
            for (int y = 0; y < height; y++) {
                int row = Math.min(h - 1, y / SHRINK) * w;
                for (int x = 0; x < width; x++) {
                    int i = row + Math.min(w - 1, x / SHRINK);
                    small[i] += (pixels[y * width + x] >> shift) & 255;
                    count[i]++;
                }
            }
            for (int i = 0; i < small.length; i++) small[i] /= count[i];
            // The brightest nearby value is paper, not ink. Blur so the estimate has no steps.
            float[] paper = filter(filter(small, w, h, 3, true), w, h, 4, false);
            for (int y = 0; y < height; y++) {
                float fy = Math.max(0, Math.min(h - 1, (y + .5f) / SHRINK - .5f));
                int y0 = (int) fy, y1 = Math.min(h - 1, y0 + 1);
                float dy = fy - y0;
                for (int x = 0; x < width; x++) {
                    float fx = Math.max(0, Math.min(w - 1, (x + .5f) / SHRINK - .5f));
                    int x0 = (int) fx, x1 = Math.min(w - 1, x0 + 1);
                    float dx = fx - x0;
                    float top = paper[y0 * w + x0] * (1 - dx) + paper[y0 * w + x1] * dx;
                    float low = paper[y1 * w + x0] * (1 - dx) + paper[y1 * w + x1] * dx;
                    float level = Math.max(32, top * (1 - dy) + low * dy);
                    int i = y * width + x;
                    int value = Math.min(255, Math.round(((pixels[i] >> shift) & 255) * 255 / level));
                    pixels[i] = (pixels[i] & ~(255 << shift)) | (value << shift);
                }
            }
        }
    }

    /** A square maximum or mean filter, run along rows then columns. */
    private static float[] filter(float[] in, int w, int h, int radius, boolean max) {
        float[] across = new float[in.length], out = new float[in.length];
        for (int pass = 0; pass < 2; pass++) {
            float[] from = pass == 0 ? in : across, to = pass == 0 ? across : out;
            for (int y = 0; y < h; y++) {
                for (int x = 0; x < w; x++) {
                    float result = 0;
                    int n = 0;
                    for (int d = -radius; d <= radius; d++) {
                        int px = pass == 0 ? x + d : x, py = pass == 0 ? y : y + d;
                        if (px < 0 || py < 0 || px >= w || py >= h) continue;
                        float v = from[py * w + px];
                        result = max ? Math.max(result, v) : result + v;
                        n++;
                    }
                    to[y * w + x] = max ? result : result / n;
                }
            }
        }
        return out;
    }

    /** Stretches the 1st to 96th percentile of brightness to the full range. */
    private static void contrast(int[] pixels) {
        int[] histogram = new int[256];
        for (int c : pixels) histogram[gray(c)]++;
        int low = percentile(histogram, pixels.length * .01), high = percentile(histogram, pixels.length * .96);
        if (high - low <= 25) return;
        int[] map = new int[256];
        for (int v = 0; v < 256; v++) map[v] = Math.max(0, Math.min(255, (v - low) * 255 / (high - low)));
        for (int i = 0; i < pixels.length; i++) {
            int c = pixels[i];
            pixels[i] = 0xff000000 | map[(c >> 16) & 255] << 16 | map[(c >> 8) & 255] << 8 | map[c & 255];
        }
    }

    private static int percentile(int[] histogram, double target) {
        long seen = 0;
        for (int v = 0; v < 256; v++) {
            seen += histogram[v];
            if (seen >= target) return v;
        }
        return 255;
    }

    /** Black where a pixel is clearly darker than its surroundings, white elsewhere. */
    private static void mono(int[] pixels, int width, int height) {
        byte[] g = new byte[pixels.length];
        for (int i = 0; i < pixels.length; i++) g[i] = (byte) gray(pixels[i]);
        long[] sums = new long[(width + 1) * (height + 1)];
        for (int y = 0; y < height; y++) {
            long row = 0;
            for (int x = 0; x < width; x++) {
                row += g[y * width + x] & 255;
                sums[(y + 1) * (width + 1) + x + 1] = sums[y * (width + 1) + x + 1] + row;
            }
        }
        for (int y = 0; y < height; y++) {
            int top = Math.max(0, y - 17), bottom = Math.min(height, y + 18);
            for (int x = 0; x < width; x++) {
                int left = Math.max(0, x - 17), right = Math.min(width, x + 18);
                long sum = sums[bottom * (width + 1) + right] - sums[top * (width + 1) + right]
                    - sums[bottom * (width + 1) + left] + sums[top * (width + 1) + left];
                long mean = sum / ((bottom - top) * (right - left));
                pixels[y * width + x] = (g[y * width + x] & 255) > mean - 13 ? 0xffffffff : 0xff000000;
            }
        }
    }
}
