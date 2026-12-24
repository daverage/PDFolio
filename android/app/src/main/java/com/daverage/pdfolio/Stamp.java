package com.daverage.pdfolio;

/** Maps a box drawn on the displayed page into PDF page coordinates. */
final class Stamp {
    /**
     * Box position and size are fractions of the displayed page, measured from its top left.
     * Returns the PDF matrix {a, b, c, d, e, f} that places a unit-square image in that box.
     */
    static float[] matrix(float x, float y, float width, float height,
                          float cropX, float cropY, float cropWidth, float cropHeight, int rotation) {
        float[] origin = point(x, y + height, cropX, cropY, cropWidth, cropHeight, rotation);
        float[] right = point(x + width, y + height, cropX, cropY, cropWidth, cropHeight, rotation);
        float[] top = point(x, y, cropX, cropY, cropWidth, cropHeight, rotation);
        return new float[]{right[0] - origin[0], right[1] - origin[1],
            top[0] - origin[0], top[1] - origin[1], origin[0], origin[1]};
    }

    private static float[] point(float u, float v, float x, float y, float w, float h, int rotation) {
        switch (((rotation % 360) + 360) % 360) {
            case 90: return new float[]{x + v * w, y + u * h};
            case 180: return new float[]{x + (1 - u) * w, y + v * h};
            case 270: return new float[]{x + (1 - v) * w, y + (1 - u) * h};
            default: return new float[]{x + u * w, y + (1 - v) * h};
        }
    }
}
