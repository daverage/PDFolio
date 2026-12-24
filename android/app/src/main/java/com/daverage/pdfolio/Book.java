package com.daverage.pdfolio;

import java.io.File;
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
        final int index, angle;

        Page(File file, String name, int index, int angle) {
            this.file = file;
            this.name = name;
            this.index = index;
            this.angle = angle;
        }

        Page rotated() {
            return new Page(file, name, index, (angle + 90) % 360);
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
}
