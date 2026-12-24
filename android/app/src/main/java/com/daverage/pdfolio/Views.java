package com.daverage.pdfolio;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.view.MotionEvent;
import android.view.ScaleGestureDetector;
import android.view.View;

import java.util.ArrayList;
import java.util.List;

/** Touch surfaces: corner cropping, signature drawing and placement, and redaction boxes. */
final class Views {
    private static final int TEAL = 0xff08786e;

    private static Paint stroke(Context context, int color, float width) {
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        paint.setColor(color);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeCap(Paint.Cap.ROUND);
        paint.setStrokeJoin(Paint.Join.ROUND);
        paint.setStrokeWidth(width * context.getResources().getDisplayMetrics().density);
        return paint;
    }

    private static RectF fit(Bitmap image, int width, int height, float margin) {
        float scale = Math.min((width - margin * 2) / image.getWidth(), (height - margin * 2) / image.getHeight());
        float w = image.getWidth() * scale, h = image.getHeight() * scale;
        return new RectF((width - w) / 2, (height - h) / 2, (width + w) / 2, (height + h) / 2);
    }

    /** Four draggable corners over a photo. */
    static final class Crop extends View {
        private final Bitmap photo;
        /** Fractions of the photo: top left, top right, bottom right, bottom left. */
        private final float[] points = {.06f, .06f, .94f, .06f, .94f, .94f, .06f, .94f};
        private final Paint line, handle = new Paint(Paint.ANTI_ALIAS_FLAG);
        private int active = -1;

        Crop(Context context, Bitmap photo) {
            super(context);
            this.photo = photo;
            line = stroke(context, TEAL, 3);
            handle.setColor(TEAL);
            setContentDescription("Drag the four corners to the edges of the page");
        }

        float[] corners() {
            float[] result = new float[8];
            for (int i = 0; i < 8; i += 2) {
                result[i] = points[i] * photo.getWidth();
                result[i + 1] = points[i + 1] * photo.getHeight();
            }
            return result;
        }

        private float margin() { return 20 * getResources().getDisplayMetrics().density; }

        @Override protected void onDraw(Canvas canvas) {
            RectF box = fit(photo, getWidth(), getHeight(), margin());
            canvas.drawBitmap(photo, null, box, new Paint(Paint.FILTER_BITMAP_FLAG));
            Path outline = new Path();
            for (int i = 0; i < 8; i += 2) {
                float x = box.left + points[i] * box.width(), y = box.top + points[i + 1] * box.height();
                if (i == 0) outline.moveTo(x, y);
                else outline.lineTo(x, y);
            }
            outline.close();
            canvas.drawPath(outline, line);
            for (int i = 0; i < 8; i += 2) {
                canvas.drawCircle(box.left + points[i] * box.width(), box.top + points[i + 1] * box.height(),
                    margin() / 2, handle);
            }
        }

        @Override public boolean onTouchEvent(MotionEvent event) {
            RectF box = fit(photo, getWidth(), getHeight(), margin());
            float x = (event.getX() - box.left) / box.width(), y = (event.getY() - box.top) / box.height();
            if (event.getActionMasked() == MotionEvent.ACTION_DOWN) {
                float best = Float.MAX_VALUE;
                for (int i = 0; i < 8; i += 2) {
                    float d = (float) Math.hypot((points[i] - x) * box.width(), (points[i + 1] - y) * box.height());
                    if (d < best) { best = d; active = i; }
                }
                getParent().requestDisallowInterceptTouchEvent(true);
            }
            if (active >= 0) {
                points[active] = Math.max(0, Math.min(1, x));
                points[active + 1] = Math.max(0, Math.min(1, y));
                invalidate();
            }
            return true;
        }
    }

    /** A blank pad for drawing a signature with a finger. */
    static final class Pad extends View {
        private final Path path = new Path();
        private final Paint ink;
        private boolean drawn;

        Pad(Context context) {
            super(context);
            ink = stroke(context, 0xff111a44, 2.5f);
            setBackgroundColor(Color.WHITE);
            setContentDescription("Draw your signature here");
        }

        void clear() {
            path.reset();
            drawn = false;
            invalidate();
        }

        /** The ink alone, trimmed, on a transparent background. Null if nothing was drawn. */
        Bitmap signature() {
            if (!drawn) return null;
            RectF bounds = new RectF();
            path.computeBounds(bounds, true);
            float pad = ink.getStrokeWidth();
            bounds.inset(-pad, -pad);
            Bitmap result = Bitmap.createBitmap(Math.max(1, Math.round(bounds.width())),
                Math.max(1, Math.round(bounds.height())), Bitmap.Config.ARGB_8888);
            Canvas canvas = new Canvas(result);
            canvas.translate(-bounds.left, -bounds.top);
            canvas.drawPath(path, ink);
            return result;
        }

        @Override protected void onDraw(Canvas canvas) { canvas.drawPath(path, ink); }

        @Override public boolean onTouchEvent(MotionEvent event) {
            float x = event.getX(), y = event.getY();
            if (event.getActionMasked() == MotionEvent.ACTION_DOWN) {
                getParent().requestDisallowInterceptTouchEvent(true);
                path.moveTo(x, y);
                path.lineTo(x + .1f, y);
            } else {
                path.lineTo(x, y);
            }
            drawn = true;
            invalidate();
            return true;
        }
    }

    /** Shows a page and lets the signature be dragged and resized on it. */
    static final class Place extends View {
        private final Bitmap page, signature;
        private float x = .5f, y = .8f, width = .35f;

        Place(Context context, Bitmap page, Bitmap signature) {
            super(context);
            this.page = page;
            this.signature = signature;
            setContentDescription("Drag the signature into position");
        }

        void width(float fraction) {
            width = fraction;
            move(x, y);
        }

        /** Left, top, width and height as fractions of the page. */
        float[] box() {
            float w = width;
            float h = w * page.getWidth() * signature.getHeight() / ((float) signature.getWidth() * page.getHeight());
            if (h > .5f) {
                w *= .5f / h;
                h = .5f;
            }
            return new float[]{Math.max(0, Math.min(1 - w, x - w / 2)), Math.max(0, Math.min(1 - h, y - h / 2)), w, h};
        }

        private void move(float newX, float newY) {
            x = Math.max(0, Math.min(1, newX));
            y = Math.max(0, Math.min(1, newY));
            invalidate();
        }

        @Override protected void onDraw(Canvas canvas) {
            RectF area = fit(page, getWidth(), getHeight(), 0);
            Paint paint = new Paint(Paint.FILTER_BITMAP_FLAG);
            canvas.drawBitmap(page, null, area, paint);
            float[] box = box();
            RectF target = new RectF(area.left + box[0] * area.width(), area.top + box[1] * area.height(),
                area.left + (box[0] + box[2]) * area.width(), area.top + (box[1] + box[3]) * area.height());
            canvas.drawBitmap(signature, null, target, paint);
            canvas.drawRect(target, stroke(getContext(), TEAL, 1));
        }

        @Override public boolean onTouchEvent(MotionEvent event) {
            RectF area = fit(page, getWidth(), getHeight(), 0);
            getParent().requestDisallowInterceptTouchEvent(true);
            move((event.getX() - area.left) / area.width(), (event.getY() - area.top) / area.height());
            return true;
        }
    }

    /** A page on which black boxes are dragged out. Two fingers zoom and move it. */
    static final class Boxes extends View {
        private final Bitmap page;
        /** Left, top, right and bottom as fractions of the page. */
        private final ArrayList<float[]> boxes = new ArrayList<>();
        private final ScaleGestureDetector pinch;
        private final Runnable changed;
        private float zoom = 1, panX, panY, startX, startY, lastX, lastY;
        private float[] drawing;
        private boolean moving;

        Boxes(Context context, Bitmap page, Runnable changed) {
            super(context);
            this.page = page;
            this.changed = changed;
            pinch = new ScaleGestureDetector(context, new ScaleGestureDetector.SimpleOnScaleGestureListener() {
                @Override public boolean onScale(ScaleGestureDetector detector) {
                    zoom = Math.max(1, Math.min(5, zoom * detector.getScaleFactor()));
                    invalidate();
                    return true;
                }
            });
            setContentDescription("Drag across anything to black it out");
        }

        List<float[]> boxes() { return new ArrayList<>(boxes); }

        void undo() {
            if (!boxes.isEmpty()) boxes.remove(boxes.size() - 1);
            invalidate();
            changed.run();
        }

        private RectF area() {
            RectF base = fit(page, getWidth(), getHeight(), 0);
            float w = base.width() * zoom, h = base.height() * zoom;
            float roomX = Math.max(0, (w - getWidth()) / 2), roomY = Math.max(0, (h - getHeight()) / 2);
            panX = Math.max(-roomX, Math.min(roomX, panX));
            panY = Math.max(-roomY, Math.min(roomY, panY));
            float left = (getWidth() - w) / 2 + panX, top = (getHeight() - h) / 2 + panY;
            return new RectF(left, top, left + w, top + h);
        }

        @Override protected void onDraw(Canvas canvas) {
            RectF area = area();
            canvas.drawBitmap(page, null, area, new Paint(Paint.FILTER_BITMAP_FLAG));
            Paint black = new Paint();
            black.setColor(Color.BLACK);
            for (float[] box : boxes) draw(canvas, area, box, black);
            if (drawing != null) {
                draw(canvas, area, drawing, black);
                draw(canvas, area, drawing, stroke(getContext(), TEAL, 2));
            }
        }

        private void draw(Canvas canvas, RectF area, float[] box, Paint paint) {
            canvas.drawRect(area.left + box[0] * area.width(), area.top + box[1] * area.height(),
                area.left + box[2] * area.width(), area.top + box[3] * area.height(), paint);
        }

        @Override public boolean onTouchEvent(MotionEvent event) {
            getParent().requestDisallowInterceptTouchEvent(true);
            pinch.onTouchEvent(event);
            int action = event.getActionMasked();
            RectF area = area();
            float x = Math.max(0, Math.min(1, (event.getX() - area.left) / area.width()));
            float y = Math.max(0, Math.min(1, (event.getY() - area.top) / area.height()));
            if (action == MotionEvent.ACTION_DOWN) {
                moving = false;
                startX = x;
                startY = y;
            } else if (event.getPointerCount() > 1) {
                float midX = (event.getX(0) + event.getX(1)) / 2, midY = (event.getY(0) + event.getY(1)) / 2;
                if (moving && action == MotionEvent.ACTION_MOVE) {
                    panX += midX - lastX;
                    panY += midY - lastY;
                }
                moving = action == MotionEvent.ACTION_MOVE || action == MotionEvent.ACTION_POINTER_DOWN;
                lastX = midX;
                lastY = midY;
                drawing = null;
            } else if (!moving && action == MotionEvent.ACTION_MOVE) {
                drawing = new float[]{Math.min(startX, x), Math.min(startY, y), Math.max(startX, x), Math.max(startY, y)};
            } else if (action == MotionEvent.ACTION_UP && drawing != null) {
                // Ignore taps and slips too small to have been meant.
                if ((drawing[2] - drawing[0]) * area.width() > 8 && (drawing[3] - drawing[1]) * area.height() > 8) {
                    boxes.add(drawing);
                    changed.run();
                }
                drawing = null;
            } else if (action == MotionEvent.ACTION_CANCEL) {
                drawing = null;
            }
            invalidate();
            return true;
        }
    }
}
