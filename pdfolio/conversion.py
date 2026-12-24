"""Reconstruct editable content from the arranged PDF pages, entirely offline."""

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from statistics import median

import pymupdf as pdf

from pdfolio import studio


@dataclass
class Block:
    kind: str
    box: pdf.Rect
    text: str = ""
    size: float = 0
    rows: list | None = None
    image: bytes = b""
    extension: str = ""


@dataclass
class Page:
    number: int
    blocks: list[Block]
    ocr: bool = False

    def plain(self):
        parts = []
        for b in self.blocks:
            if b.rows:
                parts.append(
                    "\n".join(
                        "\t".join(c.replace("\n", " ") for c in row) for row in b.rows
                    )
                )
            elif b.text:
                parts.append(b.text)
        return "\n\n".join(parts)


def clean(text):
    return re.sub(
        r"[\x00-\x08\x0b-\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "", text or ""
    ).strip()


def _picture(block):
    data = block["image"]
    if block["ext"] in ("jpeg", "jpg", "png") and not block.get("mask"):
        return Block(
            "image",
            pdf.Rect(block["bbox"]),
            image=data,
            extension="png" if block["ext"] == "png" else "jpg",
        )
    pix = pdf.Pixmap(data)
    if pix.colorspace and pix.colorspace.n > 3:
        pix = pdf.Pixmap(pdf.csRGB, pix)
    if block.get("mask"):
        if pix.alpha:
            pix = pdf.Pixmap(pix, 0)
        pix = pdf.Pixmap(pix, pdf.Pixmap(block["mask"]))
    return Block(
        "image", pdf.Rect(block["bbox"]), image=pix.tobytes("png"), extension="png"
    )


def _lines(blocks):
    for b in blocks:
        for line in b.get("lines", []):
            spans = line["spans"]
            text = clean("".join(s["text"] for s in spans))
            if not text:
                continue
            main = max(spans, key=lambda s: len(s["text"]))
            yield Block(
                "bold" if main["flags"] & 16 else "line",
                pdf.Rect(line["bbox"]),
                text,
                main["size"],
            )


def _inside(box, area):
    return pdf.Point((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2) in area


def _aligned(lines, loose):
    """Group repeated column positions. A wide word space alone isn't a column."""
    baselines = []
    for line in sorted(lines, key=lambda b: b.box.y1):
        if not baselines or line.box.y1 - baselines[-1][0].box.y1 > max(
            3, line.size * 0.35
        ):
            baselines.append([])
        baselines[-1].append(line)

    def compatible(a, b):
        if len(a) != len(b) or b[0].box.y0 - a[0].box.y1 > 2 * a[0].size:
            return False
        return all(
            min(
                abs(x.box.x0 - y.box.x0),
                abs(x.box.x1 - y.box.x1),
                abs(x.box.x0 + x.box.x1 - y.box.x0 - y.box.x1) / 2,
            )
            <= max(6, x.size * 0.85)
            for x, y in zip(a, b)
        )

    group = []
    for cells in baselines + [[]]:
        cells.sort(key=lambda b: b.box.x0)
        if not all(
            b.box.x0 - a.box.x1 > max(6, a.size * 0.7) for a, b in zip(cells, cells[1:])
        ):
            cells = []
        if group and not compatible(group[-1], cells):
            if len(group) >= (2 if loose else 3):
                rows = [[cell.text for cell in row] for row in group]
                # Avoid treating parallel columns of prose as a table.
                if (
                    loose
                    or len(rows[0]) >= 3
                    or sum(any(re.search(r"\d", v) for v in row) for row in rows) >= 2
                ):
                    box = pdf.Rect(group[0][0].box)
                    for row in group:
                        for cell in row:
                            box.include_rect(cell.box)
                    yield Block("table", box, rows=rows)
            group = []
        if len(cells) >= 2:
            group.append(cells)


def _tables(page, lines, mode):
    tables = []
    if mode != "columns" and page.get_drawings():
        for table in page.find_tables(strategy="lines_strict").tables:
            if table.row_count < 2 or table.col_count < 2:
                continue
            rows = [[clean(cell) for cell in row] for row in table.extract()]
            if sum(any(row) for row in rows) >= 2:
                tables.append(Block("table", pdf.Rect(table.bbox), rows=rows))
    remaining = [b for b in lines if not any(_inside(b.box, t.box) for t in tables)]
    if mode != "grid":
        tables.extend(_aligned(remaining, mode == "columns"))
    return sorted(tables, key=lambda t: (t.box.y0, t.box.x0))


def _ordered(items, width):
    # Full-width material separates bands of one or two columns.
    mid = width / 2
    ordered = sorted(items, key=lambda b: (round(b.box.y0 / 4), b.box.x0))
    band = []
    for divider in ordered + [None]:
        if divider and not divider.box.x0 < mid < divider.box.x1:
            band.append(divider)
            continue
        left = [b for b in band if b.box.x1 <= mid]
        right = [b for b in band if b.box.x0 >= mid]
        if (
            len(left) >= 2
            and len(right) >= 2
            and max(b.box.x1 for b in left) + 10 < min(b.box.x0 for b in right)
        ):
            yield from left
            yield from right
        else:
            yield from band
        band = []
        if divider:
            yield divider


def _flow(items, width):
    sizes = [b.size for b in items if b.size]
    body = min(12, median(sizes)) if sizes else 11
    pending = None
    last = None
    for b in _ordered(items, width):
        if b.kind in ("image", "table"):
            pending = None
            yield b
            continue
        if re.match(r"^[•▪◦‣]\s*\S", b.text):
            b.kind = "bullet"
        elif len(b.text) < 120 and (
            b.size >= max(15, body * 1.24) or b.kind == "bold" and b.size > body * 1.1
        ):
            b.kind = "h1" if b.size >= max(20, body * 1.6) else "h2"
        else:
            b.kind = "paragraph"
        if (
            pending
            and b.kind == "paragraph"
            and pending.kind in ("paragraph", "bullet")
            and abs(b.size - last.size) < max(1, b.size * 0.2)
            and abs(b.box.x0 - last.box.x0) < b.size * 1.6
            and 0.55 * b.size < b.box.y1 - last.box.y1 <= 1.62 * b.size
            and not re.match(r"^\d+[.)]\s", b.text)
            and not (
                last.text.endswith((".", "?", "!", ":"))
                and last.box.width < 0.75 * pending.box.width
            )
        ):
            pending.text = (
                pending.text.removesuffix("\u00ad")
                + ("" if pending.text.endswith(("-", "\u00ad")) else " ")
                + b.text
            )
            pending.box.include_rect(b.box)
        else:
            pending = b
            yield b
        last = b


def _scan(page):
    """Keep thin grid rules out of OCR, then restore them for table detection."""
    import cv2 as cv
    import numpy as np
    from pdfolio import vision

    rgb = vision.pixels(page, dpi=200)
    h, w = rgb.shape[:2]
    ink = cv.threshold(vision.gray(rgb), 180, 255, cv.THRESH_BINARY_INV)[1]
    rules = []
    mask = np.zeros_like(ink)
    for horizontal, kernel in [
        (True, (max(75, w // 12), 1)),
        (False, (1, max(65, h // 20))),
    ]:
        segments = cv.morphologyEx(
            ink, cv.MORPH_OPEN, cv.getStructuringElement(cv.MORPH_RECT, kernel)
        )
        for contour in cv.findContours(
            segments, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE
        )[0]:
            x, y, dx, dy = cv.boundingRect(contour)
            if min(dx, dy) > 6:
                continue
            if horizontal:
                start, end = (x, y + dy / 2), (x + dx, y + dy / 2)
            else:
                start, end = (x + dx / 2, y), (x + dx / 2, y + dy)
            rules.append((start, end))
            cv.drawContours(mask, [contour], -1, 255, cv.FILLED)
    if len(rules) >= 4:
        rgb = rgb.copy()
        rgb[cv.dilate(mask, np.ones((3, 3), np.uint8)) > 0] = 255
    pix = pdf.Pixmap(pdf.csRGB, w, h, rgb.tobytes(), False)
    pix.set_dpi(200, 200)
    scan = pdf.open(
        stream=pix.pdfocr_tobytes(language="eng", tessdata=str(studio.tessdir()))
    )
    if len(rules) >= 4:
        scanned = scan[0]
        shape = scanned.new_shape()
        for start, end in rules:
            shape.draw_line(pdf.Point(start) * 0.36, pdf.Point(end) * 0.36)
        shape.finish(width=0.6)
        shape.commit()
    return scan


def analyse(
    page, number, kind, *, pictures=False, mode="auto", ocr=False, source_lines=False
):
    """Return detached content so no page or temporary OCR document must stay open."""
    if kind != "images" and ocr and not page.get_text().strip():
        with _scan(page) as scan:
            result = analyse(
                scan[0], number, kind, mode=mode, source_lines=source_lines
            )
            result.ocr = True
            return result
    if kind == "text" and source_lines:
        text = page.get_text().rstrip("\n")
        return Page(number, [Block("source", page.rect, text)] if text.strip() else [])
    flags = pdf.TEXTFLAGS_DICT
    if not (kind == "images" or kind == "word" and pictures):
        flags &= ~pdf.TEXT_PRESERVE_IMAGES
    raw = page.get_text("dict", flags=flags)["blocks"]
    images = [_picture(b) for b in raw if b["type"] == 1]
    if kind == "images":
        return Page(number, images)
    lines = list(_lines(raw))
    tables = _tables(page, lines, mode)
    if kind == "excel":
        return Page(number, tables)
    items = [b for b in lines if not any(_inside(b.box, t.box) for t in tables)]
    width = (page.rect * page.derotation_matrix).width
    return Page(number, list(_flow(items + tables + images, width)))


def word(pages):
    from docx import Document
    from docx.shared import Inches, Pt

    doc = Document()
    doc.core_properties.author = "PDFolio"
    doc.core_properties.comments = ""
    doc.styles["Normal"].font.size = Pt(11)
    for page in pages:
        for block in page.blocks:
            if block.rows:
                cols = len(block.rows[0])
                if cols > 63:
                    raise ValueError("This table is too wide for Word. Try Excel.")
                table = doc.add_table(rows=0, cols=cols)
                table.style = "Table Grid"
                for row in block.rows:
                    for cell, value in zip(table.add_row().cells, row):
                        cell.text = value
            elif block.image:
                width = max(
                    0.2,
                    min(
                        6,
                        block.box.width / 72,
                        8 * block.box.width / max(1, block.box.height),
                    ),
                )
                doc.add_picture(BytesIO(block.image), width=Inches(width))
            elif block.kind == "bullet":
                doc.add_paragraph(block.text[1:].lstrip(), style="List Bullet")
            elif block.kind in ("h1", "h2"):
                doc.add_heading(block.text, level=int(block.kind[1]))
            else:
                doc.add_paragraph(block.text)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _numeric(value):
    # Keep codes, long identifiers, dates and locale-dependent separators literal.
    return bool(
        re.fullmatch(r"-?(?:0|[1-9]\d*)(?:\.\d+)?", value, re.ASCII)
        and sum(c.isdigit() for c in value) <= 15
    )


def excel(pages, numbers=True):
    import xlsxwriter

    buf = BytesIO()
    tables = [
        (page.number, i, b.rows)
        for page in pages
        for i, b in enumerate(page.blocks, 1)
        if b.rows
    ]
    if not tables:
        raise ValueError("No tables found. Try aligned columns or run OCR first.")
    with xlsxwriter.Workbook(
        buf, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False}
    ) as book:
        header = book.add_format(
            {
                "bold": True,
                "bg_color": "#0B7167",
                "font_color": "white",
                "text_wrap": True,
            }
        )
        for page, index, rows in tables:
            sheet = book.add_worksheet(f"Page {page} - Table {index}")
            sheet.freeze_panes(1, 0)
            widths = [10] * len(rows[0])
            for r, row in enumerate(rows):
                for c, value in enumerate(row):
                    widths[c] = min(65, max(widths[c], len(value) + 3))
                    if numbers and _numeric(value):
                        code = sheet.write_number(
                            r, c, float(value), header if not r else None
                        )
                    else:
                        code = sheet.write_string(
                            r, c, value, header if not r else None
                        )
                    if code:
                        raise ValueError(
                            f"Excel cannot store the cell on page {page}, row {r + 1}, column {c + 1}."
                        )
            for c, width in enumerate(widths):
                sheet.set_column(c, c, width)
    return buf.getvalue()


def pictures(pages, unique=True):
    seen = set()
    for page in pages:
        for i, b in enumerate(page.blocks, 1):
            if not b.image:
                continue
            digest = sha256(b.image).digest()
            if unique and digest in seen:
                continue
            seen.add(digest)
            yield f"page-{page.number:04}-image-{i:03}.{b.extension}", b.image


def save(dest, pages, kind, *, numbers=True, unique=True):
    dest = Path(dest)
    if not any(p.blocks for p in pages):
        raise ValueError("No matching content to save.")
    if kind == "images":
        dest.mkdir()
        created = []
        try:
            for name, data in pictures(pages, unique):
                with (dest / name).open("xb") as f:
                    created.append(dest / name)
                    f.write(data)
        except Exception:
            for path in created:
                path.unlink(missing_ok=True)
            dest.rmdir()
            raise
        return
    if kind == "text":
        data = "\n\f\n".join(p.plain() for p in pages).encode("utf-8")
    elif kind == "word":
        data = word(pages)
    elif kind == "excel":
        data = excel(pages, numbers)
    else:
        raise ValueError("Unknown conversion format.")
    stream = dest.open("xb")
    try:
        with stream:
            stream.write(data)
    except Exception:
        dest.unlink(missing_ok=True)
        raise
