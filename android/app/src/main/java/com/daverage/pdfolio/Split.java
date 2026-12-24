package com.daverage.pdfolio;

import java.util.ArrayList;
import java.util.List;

/** Page ranges for splitting. Each range is {first, end) with zero-based positions. */
final class Split {
    /** A new file starts at every marked position after the first page. */
    static List<int[]> before(List<Integer> marks, int pages) {
        List<int[]> ranges = new ArrayList<>();
        int start = 0;
        for (int i = 1; i < pages; i++) {
            if (!marks.contains(i)) continue;
            ranges.add(new int[]{start, i});
            start = i;
        }
        if (pages > 0) ranges.add(new int[]{start, pages});
        return ranges;
    }

    static List<int[]> every(int size, int pages) {
        List<int[]> ranges = new ArrayList<>();
        if (size < 1) return ranges;
        for (int start = 0; start < pages; start += Math.min(size, pages)) {
            ranges.add(new int[]{start, Math.min(pages, start + Math.min(size, pages))});
        }
        return ranges;
    }

    static String describe(List<int[]> ranges) {
        StringBuilder text = new StringBuilder(ranges.size() + (ranges.size() == 1 ? " file: " : " files: "));
        for (int i = 0; i < ranges.size(); i++) {
            if (i == 8 && ranges.size() > 9) {
                text.append(", …");
                break;
            }
            int first = ranges.get(i)[0] + 1, last = ranges.get(i)[1];
            text.append(i == 0 ? "pages " : ", ").append(first);
            if (last != first) text.append('–').append(last);
        }
        return text.toString();
    }
}
