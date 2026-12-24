"""Source-based edit recipes. Project files never open external paths."""

import json
import os
import re
import tempfile
from pathlib import Path

import pymupdf as pdf

from pdfolio import studio, vision


def apply(doc, n, op):
    kind, value = op
    page = doc[n]
    if kind == "Redacted":
        if not value:
            raise ValueError("Empty redaction")
        return studio.flatten(page, value)
    if kind == "Restored":
        out = vision.scan_page(page, value)
    elif kind == "OCR":
        if not re.fullmatch("[a-zA-Z0-9_]+", value):
            raise ValueError("Invalid OCR language")
        out = studio.flatten(page, lang=value)
    else:
        out = pdf.open()
        out.insert_pdf(doc, from_page=n, to_page=n)
        if kind == "Rotated" and value in (90, 180, 270, -90):
            out[0].set_rotation((page.rotation + value) % 360)
        elif kind == "Crop":
            if len(value) != 4 or not all(0 <= v <= 1 for v in value):
                raise ValueError("Invalid crop")
            r = (
                pdf.Rect(*value)
                * pdf.Matrix(page.rect.width, page.rect.height)
                * page.derotation_matrix
            )
            pt = page.cropbox_position
            out[0].set_cropbox(r + (pt.x, pt.y, pt.x, pt.y))
        elif kind == "Bookmark":
            if value:
                title, level = value if isinstance(value, list) else (str(value), 1)
                if level not in [1, 2, 3]:
                    raise ValueError("Unknown heading level")
                out.set_toc([[1, title, 1]])
                out.folio_level = level
        else:
            raise ValueError("Unknown edit")
    out.set_metadata(doc.metadata)
    if studio.language(doc):
        out.xref_set_key(
            out.pdf_catalog(), "Lang", pdf.get_pdf_str(studio.language(doc))
        )
    if kind != "Bookmark":
        titles = [[1, title, 1] for _, title, num in doc.get_toc() if num == n + 1]
        if titles:
            out.set_toc(titles)
            out.folio_level = getattr(doc, "folio_level", 1)
    return out


def recipe(desk, key):
    return desk.recipes.get(key, (key, []))


def step(desk, key, op):
    source, n = key
    base, ops = recipe(desk, key)
    doc = apply(desk.docs[source], n, op)
    new = desk.derived(doc, op[0], source)
    desk.recipes[new] = (base, [*ops, op])
    return new


def replay(desk, key, ops):
    for op in ops:
        key = step(desk, key, op)
    return key


def save(desk, path):
    path = Path(path)
    if path.suffix.lower() != ".folio" or path.resolve() in desk.docs:
        raise ValueError("Choose a .folio file.")
    pages = []
    for key in desk.pages:
        (source, n), ops = recipe(desk, key)
        if source.is_absolute():
            ref = {"name": source.name, "sha256": desk.hashes[source], "page": n}
        else:
            page = desk.docs[source][n]
            ref = {"blank": [page.rect.width, page.rect.height]}
        pages.append({"source": ref, "edits": ops})
    data = json.dumps(dict(folio=1, pages=pages), ensure_ascii=False)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        tmp = Path(file.name)
        file.write(data.encode())
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def load(desk, path):
    if Path(path).stat().st_size > 10_000_000:
        raise ValueError("Project too large")
    project = json.loads(Path(path).read_text(encoding="utf8"))
    if project.get("folio") != 1:
        raise ValueError("Unsupported project format")
    available = {value: key for key, value in desk.hashes.items()}
    missing = {
        row["source"]["name"]
        for row in project["pages"]
        if "blank" not in row["source"] and row["source"]["sha256"] not in available
    }
    if missing:
        raise ValueError(
            "Add these original files first, then open the project again. Files must match the saved version.\n"
            + "\n".join(sorted(missing))
        )
    pages = []
    for entry in project["pages"]:
        ref = entry["source"]
        if "blank" in ref:
            w, h = ref["blank"]
            if not 1 <= w <= 14400 or not 1 <= h <= 14400:
                raise ValueError("Invalid blank size")
            doc = pdf.open()
            doc.new_page(width=w, height=h)
            key = desk.derived(doc, "Blank")
        else:
            source = available[ref["sha256"]]
            if not 0 <= ref["page"] < len(desk.docs[source]):
                raise ValueError("Invalid source page")
            key = (source, ref["page"])
        pages.append(replay(desk, key, entry["edits"]))
    desk.change(pages)
