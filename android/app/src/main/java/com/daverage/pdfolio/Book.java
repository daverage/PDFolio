package com.daverage.pdfolio;

import java.io.BufferedReader;
import java.io.File;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** One immutable entry for each page in the current arrangement. */
final class Book {
    static final class Page {
        final File file;
        final String name;
        /** shown is the page number within the original document, which outlives rewritten files. */
        final int index, angle, shown;

        Page(File file, String name, int index, int angle) {
            this(file, name, index, angle, index);
        }

        Page(File file, String name, int index, int angle, int shown) {
            this.shown = shown;
            this.file = file;
            this.name = name;
            this.index = index;
            this.angle = angle;
        }

        Page rotated() {
            return new Page(file, name, index, (angle + 90) % 360, shown);
        }
    }

    private final ArrayList<Page> pages = new ArrayList<>();
    private final Set<Page> selected = new HashSet<>();
    private final ArrayDeque<List<Page>> history = new ArrayDeque<>();

    int size() { return pages.size(); }
    Page get(int index) { return pages.get(index); }
    int count() { return selected.size(); }
    boolean checked(int i) { return selected.contains(get(i)); }
    boolean canUndo() { return !history.isEmpty(); }
    void deselect() { selected.clear(); }
    void toggle(int i) {
        if (!selected.add(get(i))) selected.remove(get(i));
    }

    List<Page> snapshot(boolean selectionOnly) {
        List<Page> result = new ArrayList<>(pages);
        if (selectionOnly) result.retainAll(selected);
        return result;
    }

    private void remember() {
        if (history.size() == 20) history.removeFirst();
        history.addLast(snapshot(false));
    }

    void add(List<Page> input) {
        if (input.isEmpty()) return;
        remember();
        pages.addAll(input);
        deselect();
    }

    void undo() {
        if (!canUndo()) return;
        pages.clear();
        pages.addAll(history.removeLast());
        deselect();
    }

    void remove() {
        if (count() == 0) return;
        remember();
        pages.removeAll(selected);
        deselect();
    }

    void rotate() {
        if (count() == 0) return;
        remember();
        for (int i = 0; i < size(); i++) {
            if (!selected.remove(get(i))) continue;
            Page replacement = get(i).rotated();
            pages.set(i, replacement);
            selected.add(replacement);
        }
    }

    // Position is a gap in the original grid, including before first and after last.
    void move(int from, int gap) {
        if (from < 0 || from >= size() || gap < 0 || gap > size()) return;
        List<Page> moving = checked(from) ? snapshot(true) : Collections.singletonList(get(from));
        List<Page> result = snapshot(false);
        Set<Page> movingSet = new HashSet<>(moving);
        int offset = 0;
        for (int i = 0; i < gap; i++) if (!movingSet.contains(get(i))) offset++;
        result.removeAll(movingSet);
        result.addAll(offset, moving);
        if (result.equals(pages)) return;
        remember();
        pages.clear();
        pages.addAll(result);
    }

    void nudge(int direction) {
        if (count() == 0) return;
        boolean back = direction < 0;
        if (checked(back ? 0 : size()-1)) return;
        remember();
        for (int j = 0; j < size(); j++) {
            int i = back ? j : size() - j - 1;
            if (checked(i)) Collections.swap(pages, i, i + (back ? -1 : 1));
        }
    }

    /** Copies each selected page after itself and selects the copies. */
    void duplicate() {
        if (count() == 0) return;
        remember();
        Set<Page> copies = new HashSet<>();
        for (int i = 0; i < size(); i++) {
            Page page = get(i);
            if (!selected.contains(page)) continue;
            Page copy = new Page(page.file, page.name, page.index, page.angle, page.shown);
            pages.add(++i, copy);
            copies.add(copy);
        }
        deselect();
        selected.addAll(copies);
    }

    /** The gap after the last selected page, or the end. */
    int insertionPoint() {
        for (int i = size() - 1; i >= 0; i--) if (checked(i)) return i + 1;
        return size();
    }

    void insert(int at, Page page) {
        remember();
        pages.add(at, page);
        deselect();
    }

    boolean replace(Page old, Page replacement) {
        int i = pages.indexOf(old);
        if (i < 0) return false;
        remember();
        pages.set(i, replacement);
        if (selected.remove(old)) selected.add(replacement);
        return true;
    }

    /** Swaps several pages as one undoable step. */
    void replaceAll(java.util.Map<Page, Page> changes) {
        if (Collections.disjoint(pages, changes.keySet())) return;
        remember();
        for (int i = 0; i < size(); i++) {
            Page replacement = changes.get(get(i));
            if (replacement == null) continue;
            if (selected.remove(get(i))) selected.add(replacement);
            pages.set(i, replacement);
        }
    }

    /**
     * How many pages are fronts when front and back scans are combined. With exactly two source
     * files the first is the fronts; otherwise the fronts are the first half.
     */
    int fronts() {
        Set<java.io.File> files = new HashSet<>();
        for (Page page : pages) files.add(page.file);
        if (files.size() == 2) {
            int n = 0;
            while (n < size() && get(n).file.equals(get(0).file)) n++;
            boolean together = true;
            for (int i = n; i < size(); i++) together &= !get(i).file.equals(get(0).file);
            if (together) return n;
        }
        return (size() + 1) / 2;
    }

    /** Alternates the fronts with the backs that follow them. */
    void interleave(boolean backsReversed) {
        if (size() < 3) return;
        int split = fronts();
        List<Page> front = new ArrayList<>(pages.subList(0, split));
        List<Page> back = new ArrayList<>(pages.subList(split, size()));
        if (backsReversed) Collections.reverse(back);
        List<Page> result = new ArrayList<>();
        for (int i = 0; i < Math.max(front.size(), back.size()); i++) {
            if (i < front.size()) result.add(front.get(i));
            if (i < back.size()) result.add(back.get(i));
        }
        if (result.equals(pages)) return;
        remember();
        pages.clear();
        pages.addAll(result);
        deselect();
    }

    void clear() {
        pages.clear();
        selected.clear();
        history.clear();
    }

    /** Writes the arrangement so it survives the app being closed. Files are siblings of target. */
    void save(File target) throws IOException {
        File temp = new File(target.getPath() + ".tmp");
        try (Writer out = new OutputStreamWriter(Files.newOutputStream(temp.toPath()), StandardCharsets.UTF_8)) {
            for (Page page : pages) {
                String index = page.shown == page.index ? "" + page.index : page.index + ":" + page.shown;
                out.write(page.file.getName() + "\t" + index + "\t" + page.angle + "\t"
                    + page.name.replaceAll("[\\t\\r\\n]", " ") + "\n");
            }
        }
        Files.move(temp.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING);
    }

    /** Restores a saved arrangement, skipping anything missing or damaged. */
    void load(File source) {
        clear();
        if (!source.isFile()) return;
        try (BufferedReader in = new BufferedReader(
                new InputStreamReader(Files.newInputStream(source.toPath()), StandardCharsets.UTF_8))) {
            String line;
            while ((line = in.readLine()) != null) {
                String[] part = line.split("\t", 4);
                if (part.length != 4) continue;
                File file = new File(source.getParentFile(), new File(part[0]).getName());
                if (!file.isFile()) continue;
                String[] index = part[1].split(":", 2);
                pages.add(new Page(file, part[3], Integer.parseInt(index[0]), Integer.parseInt(part[2]),
                    Integer.parseInt(index[index.length - 1])));
            }
        } catch (IOException | NumberFormatException ignored) {
            // Keep whatever was read before the damage.
        }
    }
}
