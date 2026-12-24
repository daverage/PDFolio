"""Explainable local document suggestions. All page numbers are zero based."""

import ipaddress
import math
import re
import statistics
from collections import Counter, defaultdict

import numpy as np
import pymupdf as pdf

from pdfolio import vision

STOP = set(
    "and the this that with are from have into has your you can which for will not but was its they page more than their these about our all also may only were would been".split()
)
CATEGORIES = {
    "Invoice": "invoice subtotal vat overdue payable remittance",
    "Bank statement": "balance deposits withdrawals transactions debit credit",
    "Contract": "agreement parties hereby terms clause termination",
    "Report": "report executive findings summary analysis",
    "Letter": "dear sincerely regards faithfully",
    "Receipt": "receipt paid purchase cashier",
}
PATTERNS = {
    "Email": r"[\w.+-]+@[\w.-]+\.[a-z]{2,}",
    "NI number": r"\b[A-Z]{2}\s?\d{2}\s?\d{2}\s?\d{2}\s?[A-D]\b",
    "Postcode": r"\b[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2}\b",
    "IP address": r"\b(?:\d{1,3}\.){3}\d{1,3}\b",
    "Card number": r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)",
    "Phone": r"(?<!\w)\+?\d[\d ().-]{7,20}\d(?!\w)",
}


def tokens(text):
    return [w for w in re.findall(r"[^\W\d_]{3,}", text.lower()) if w not in STOP]


def classify(text):
    counts = Counter(tokens(text))
    scores = {
        key: sum(min(3, counts[w]) for w in words.split())
        for key, words in CATEGORIES.items()
    }
    return max(scores, key=scores.get) if max(scores.values()) else "Document"


def summarise(texts):
    sentences = [
        (n, s.strip())
        for n, t in enumerate(texts)
        for s in re.split(r"(?<=[.!?])\s+|\n\s*\n", t)
        if 25 < len(s.strip()) < 650
    ]
    df = Counter(word for t in texts for word in set(tokens(t)))
    freq = Counter(w for t in texts for w in tokens(t))
    weights = {
        w: (1 + math.log(c)) * (1 + math.log((1 + len(texts)) / (1 + df[w])))
        for w, c in freq.items()
    }

    def rank(pair):
        words = tokens(pair[1])
        return sum(weights.get(w, 0) for w in set(words)) / max(1, len(words)) ** 0.65

    chosen = []
    for n, s in sorted(sentences, key=rank, reverse=True):
        if not any(s == old for _, old in chosen):
            chosen.append((n, s))
        if len(chosen) >= 6:
            break
    return sorted(weights, key=weights.get, reverse=True)[:10], sorted(
        chosen, key=lambda pair: pair[0]
    )


def secret_hits(page, text):
    found = []
    for name, pattern in PATTERNS.items():
        for match in re.finditer(pattern, text, re.I):
            value = match.group()
            if name == "IP address":
                try:
                    ipaddress.ip_address(value)
                except ValueError:
                    continue
            if name == "Phone" and not 8 <= sum(c.isdigit() for c in value) <= 15:
                continue
            for rect in page.search_for(value):
                box = rect * page.rotation_matrix
                if not any(box == pdf.Rect(old[1]) for old in found):
                    found.append((name, tuple(box)))
    return found


def privacy(doc):
    flags = []
    if doc.version_count > 1:
        flags.append("Earlier revisions present")
    if doc.get_xml_metadata() or any(
        doc.metadata.get(k)
        for k in ["author", "producer", "creator", "subject", "keywords"]
    ):
        flags.append("Document metadata present")
    if doc.embfile_count():
        flags.append("Embedded attachments")
    patterns = {
        "/Launch": "External launch action",
        "/JavaScript": "JavaScript action",
        "/EmbeddedFile": "Embedded file data",
        "/OCProperties": "Optional layers",
        "/URI": "External link",
    }
    for x in range(1, doc.xref_length()):
        value = doc.xref_object(x)
        for marker, name in patterns.items():
            if marker in value and name not in flags:
                flags.append(name)
    return flags


def pale_text(span):
    rgb = [(span["color"] >> shift & 255) / 255 for shift in (16, 8, 0)]
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
    luminance = sum(v * k for v, k in zip(linear, (0.2126, 0.7152, 0.0722)))
    return 1.05 / (luminance + 0.05) < (
        3 if span["size"] >= 18 or span["size"] >= 14 and span["flags"] & 16 else 4.5
    )


def layout(page):
    blocks = page.get_text(
        "dict", flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES
    )["blocks"]
    lines = [line for b in blocks for line in b.get("lines", []) if line["spans"]]
    sizes = [
        round(s["size"])
        for line in lines
        for s in line["spans"]
        for _ in range(min(80, len(s["text"])))
    ]
    body = statistics.median(sizes) if sizes else 11
    items = []
    previous = 0
    for b in blocks:
        text = " ".join(
            "".join(s["text"] for s in line["spans"]) for line in b["lines"]
        ).strip()
        if not text:
            continue
        spans = [s for line in b["lines"] for s in line["spans"]]
        size = max(s["size"] for s in spans)
        issues = []
        level = 0
        if len(text) < 125 and (
            size >= body * 1.18
            or size >= 17
            or (size >= body and spans[0]["flags"] & 16)
        ):
            level = (
                1 if size >= max(body * 1.6, 18) else 2 if size >= body * 1.25 else 3
            )
            if previous and level > previous + 1:
                issues.append("Check heading level jump")
            previous = level
        if any(s["size"] < 9 for s in spans):
            issues.append("Small type")
        if any(pale_text(s) for s in spans):
            issues.append("Check contrast on light background")
        if re.search(r"^(?:[•▪–-]|\d+[.)])\s", text):
            issues.append("Check list semantics")
        items.append(
            dict(
                box=tuple(pdf.Rect(b["bbox"]) * page.rotation_matrix),
                text=text,
                level=level,
                issues=issues,
            )
        )
    # Column grouping between spanning headings.
    mid = page.rect.width / 2
    left = [e for e in items if e["box"][2] < mid + 3]
    right = [e for e in items if e["box"][0] > mid - 3]
    columns = len(left) >= 2 and len(right) >= 2
    if columns:
        bands = sorted(e["box"][1] for e in items if e not in left and e not in right)

        def order(e):
            x, y = e["box"][:2]
            return (
                sum(v <= y for v in bands),
                0 if e not in left + right else 1 if x < mid else 2,
                y,
            )

        ordered = sorted(items, key=order)
    else:
        ordered = sorted(items, key=lambda e: (round(e["box"][1] / 5), e["box"][0]))
    if ordered != items and ordered:
        ordered[0]["issues"].append("Layout order differs from extraction order")
    for image in page.get_image_info():
        ordered.append(
            dict(
                box=tuple(pdf.Rect(image["bbox"]) * page.rotation_matrix),
                text="Image",
                level=0,
                issues=["Review image description"],
            )
        )
    return ordered


def tag_checks(doc):
    issues = []
    roles = Counter()
    for x in range(1, doc.xref_length()):
        obj = doc.xref_object(x)
        role = re.search(r"/S\s*/(\w+)", obj)
        if not role:
            continue
        name = role[1]
        roles[name] += 1
        if "/StructElem" in obj and re.search(r"/K\s*(?:\[\s*\]|null)", obj):
            issues.append("Empty structure element")
        if name == "Figure" and "/Alt" not in obj:
            issues.append("Figure without direct alternative text")
    if roles["Table"] and not roles["TH"]:
        issues.append("No tagged table header found")
    if roles["L"] and not roles["LI"]:
        issues.append("List without tagged list items")
    if not roles["Table"] and any(
        len(p.get_drawings()) >= 5 and p.find_tables().tables for p in doc
    ):
        issues.append("Possible untagged table")
    return [f"{label} ({count})" for label, count in Counter(issues).items()]


def analyse(doc, tick=lambda i: None):
    pages = []
    edge = defaultdict(set)
    prior = []
    for n, page in enumerate(doc):
        tick(n)
        rgb = vision.pixels(page)
        code, small, blank = vision.fingerprint(rgb)
        text = page.get_text().strip()
        blocks = layout(page)
        issues = []
        if blank and not text:
            issues.append("Possibly blank")
        if any(s["type"] == 3 or s["opacity"] == 0 for s in page.get_texttrace()):
            issues.append("Invisible text (may be OCR)")
        if page.cropbox != page.mediabox or any(
            not page.rect.contains(pdf.Rect(b["bbox"]) * page.rotation_matrix)
            for b in page.get_image_info()
        ):
            issues.append("Check content beyond crop")
        if list(page.annots()):
            issues.append("Annotations present")
        skew = vision.skew(vision.gray(rgb))
        if abs(skew) > 0.5:
            issues.append(f"Possible skew {skew}°")
        if vision.gutter(rgb):
            issues.append("Possible two-page spread")
        for old, oldcode, thumb in prior:
            if (oldcode ^ code).bit_count() > 18:
                continue
            if np.array_equal(thumb, small) or (
                not blank and vision.close_match(thumb, small)
            ):
                issues.append(f"Visual match with page {old + 1}")
                break
        prior.append((n, code, small))
        for b in blocks:
            if (
                b["box"][1] < 0.1 * page.rect.height
                or b["box"][3] > 0.9 * page.rect.height
            ):
                line = re.sub(r"\d+", "#", b["text"][:100])
                if line != "Image":
                    edge[line].add(n)
        title = next(
            (b["text"] for b in blocks if b["level"]), text.split("\n")[0][:75]
        )
        pages.append(
            dict(
                text=text,
                title=title,
                category=classify(text),
                blocks=blocks,
                issues=issues,
                hits=secret_hits(page, text),
                boundary=n == 0,
            )
        )
    repeating = [k for k, v in edge.items() if len(v) >= max(2, len(doc) * 0.5)]
    for i, p in enumerate(pages):
        if not i:
            continue
        prev = pages[i - 1]
        p["boundary"] = bool(
            "Possibly blank" in prev["issues"]
            or (p["category"] != "Document" and p["category"] != prev["category"])
            or re.search(r"\bpage\s+1\s+(?:of|/)\s*\d+", p["text"], re.I)
            or (
                p["title"] not in repeating
                and any(b["level"] == 1 for b in p["blocks"])
                and len(set(tokens(p["text"])) & set(tokens(prev["text"]))) < 3
            )
        )
    keywords, summary = summarise([p["text"] for p in pages])
    return dict(
        pages=pages,
        summary=summary,
        keywords=keywords,
        repeating=repeating,
        privacy=privacy(doc),
        tags=tag_checks(doc),
    )


def command(text):
    """Parse whole clauses. Reject unsupported or ambiguous requests."""
    plan = []
    for part in re.split(
        r"\s*(?:,|\band\b|\bthen\b)\s*", text.lower().strip().rstrip(".")
    ):
        if not part:
            continue
        if re.fullmatch(r"(?:remove|delete) (?:all )?blank pages", part):
            plan.append(("blank", None))
        elif re.fullmatch(r"rotate (?:all )?upside[ -]down pages", part):
            plan.append(("orientation", None))
        elif re.fullmatch(r"(?:reverse|reverse pages|reverse page order)", part):
            plan.append(("reverse", None))
        elif re.fullmatch(r"(?:deskew|straighten)(?: all)?(?: pages)?", part):
            plan.append(("deskew", None))
        elif re.fullmatch(r"(?:add |generate )?bookmarks", part):
            plan.append(("bookmarks", None))
        elif re.fullmatch(r"summarise|summarize|summarise document", part):
            plan.append(("summary", None))
        elif m := re.fullmatch(
            r"compress(?: (?:this|pdf))? (?:under|below|to) (\d{1,4})\s*mb", part
        ):
            if not int(m[1]):
                raise ValueError("Use a positive MB target.")
            plan.append(("compress", int(m[1])))
        else:
            raise ValueError("Unsupported command: " + part)
    if not plan:
        raise ValueError("Enter a command first.")
    return plan


def verify(doc, term):
    from pdfolio import studio

    def contains(value):
        return " ".join(term.casefold().split()) in " ".join(value.casefold().split())

    results = privacy(doc)
    if contains(str(doc.metadata) + doc.get_xml_metadata() + str(doc.get_toc())):
        results.append("Match in document information or bookmarks")
    for i, page in enumerate(doc):
        if contains(page.get_text(clip=pdf.INFINITE_RECT())):
            results.append(f"Match in page {i + 1} text")
        if any(contains(str(a.info)) for a in page.annots()):
            results.append(f"Match in page {i + 1} annotations")
        if studio.tessdir() and (studio.tessdir() / "eng.traineddata").exists():
            with studio.flatten(page, lang="eng") as scan:
                if contains(scan[0].get_text()):
                    results.append(f"Match in page {i + 1} OCR")
        elif "OCR unavailable" not in results:
            results.append("OCR unavailable")
    # A visible page can hide the original image underneath a black overlay.
    seen = set()
    for page in doc:
        for ref, mask, w, h, *_ in page.get_images(full=True):
            if not ref or ref in seen:
                continue
            seen.add(ref)
            if (
                w * h > 20000000
                or not studio.tessdir()
                or not (studio.tessdir() / "eng.traineddata").exists()
            ):
                results.append(f"Source image {ref} skipped (size or missing OCR data)")
                continue
            try:
                pix = pdf.Pixmap(doc, ref)
                if pix.alpha:
                    pix = pdf.Pixmap(pix, 0)
                if pix.colorspace and pix.colorspace.n != 3:
                    pix = pdf.Pixmap(pdf.csRGB, pix)
                with pdf.open(
                    stream=pix.pdfocr_tobytes(
                        language="eng", tessdata=str(studio.tessdir())
                    )
                ) as image:
                    if contains(image[0].get_text()):
                        results.append(f"Match in embedded image {ref}")
            except Exception:
                results.append(f"Could not check source image {ref}")
    for x in range(1, doc.xref_length()):
        if contains(doc.xref_object(x)):
            results.append("Match in PDF objects")
            break
    return results
