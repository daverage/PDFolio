"""Local PDF processing. Editing creates new pages, leaving source documents intact."""

import hashlib
import os
import re
import secrets
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import pymupdf as pdf


@dataclass
class Options:
    title: str | None = None
    language: str | None = None
    password: str = ""
    printing: bool = True
    editing: bool = True
    metadata: bool = False
    annotations: bool = False
    attachments: bool = False
    javascript: bool = False
    numbers: bool = False
    dpi: int = 0
    quality: int = 85
    limit: int = 0
    adaptive: str = ""


def language(doc):
    kind, value = doc.xref_get_key(doc.pdf_catalog(), "Lang")
    return value if kind == "string" else ""


def complete(docs, group):
    source = group[0][0]
    return len(group) == len(docs[source]) and all(
        key == (source, i) for i, key in enumerate(group)
    )


def outline(docs, group):
    by_source = {}
    for i, (source, n) in enumerate(group, 1):
        by_source.setdefault(source, {}).setdefault(n + 1, i)
    entries = []
    for source, positions in by_source.items():
        for level, title, page in docs[source].get_toc():
            if page in positions:
                entries.append(
                    [
                        getattr(docs[source], "folio_level", level),
                        title,
                        positions[page],
                    ]
                )
    entries.sort(key=lambda e: e[2])
    level = 0
    for entry in entries:
        level = entry[0] = min(level + 1, entry[0])
    return entries


def compose(docs, group):
    first = docs[group[0][0]]
    if complete(docs, group):
        return pdf.open(stream=first.tobytes(encryption=pdf.PDF_ENCRYPT_NONE))
    out = pdf.open()
    # Copy contiguous runs together so links within each run survive.
    i = 0
    while i < len(group):
        source, start = group[i]
        j = i + 1
        while j < len(group) and group[j] == (source, start + j - i):
            j += 1
        out.insert_pdf(docs[source], from_page=start, to_page=start + j - i - 1)
        i = j
    out.set_metadata(first.metadata)
    if language(first):
        out.xref_set_key(out.pdf_catalog(), "Lang", pdf.get_pdf_str(language(first)))
    toc = outline(docs, group)
    if toc:
        out.set_toc(toc)
    return out


def prepare(doc, opt):
    if opt.metadata:
        doc.set_metadata({})
        doc.del_xml_metadata()
    else:
        if opt.title is not None:
            doc.set_metadata(dict(doc.metadata, title=opt.title))
            if doc.get_xml_metadata():
                doc.del_xml_metadata()
    if opt.language is not None:
        doc.xref_set_key(
            doc.pdf_catalog(),
            "Lang",
            pdf.get_pdf_str(opt.language) if opt.language else "null",
        )
    if opt.attachments:
        for x in range(1, doc.xref_length()):
            if doc.xref_get_key(x, "AF")[0] != "null":
                doc.xref_set_key(x, "AF", "null")
        for name in doc.embfile_names():
            doc.embfile_del(name)
    if opt.javascript:
        doc.scrub(
            attached_files=False,
            clean_pages=False,
            embedded_files=False,
            hidden_text=False,
            javascript=True,
            metadata=False,
            redactions=False,
            remove_links=False,
            reset_fields=False,
            reset_responses=False,
            thumbnails=False,
            xml_metadata=False,
        )
        for x in range(1, doc.xref_length()):
            if doc.xref_get_key(x, "S")[1] == "/JavaScript":
                doc.update_object(x, "<<>>")
            elif re.search(r"/S\s*/JavaScript\b", doc.xref_object(x)):
                raise ValueError(
                    "Nested script action detected. Cannot safely remove it from this PDF."
                )
    if opt.annotations or opt.attachments or opt.numbers:
        for page in doc:
            for annot in list(page.annots()):
                if opt.annotations or (
                    opt.attachments and annot.type[0] == pdf.PDF_ANNOT_FILE_ATTACHMENT
                ):
                    page.delete_annot(annot)
            if opt.numbers:
                point = (
                    pdf.Point(page.rect.width / 2 - 5, page.rect.height - 15)
                    * page.derotation_matrix
                )
                page.insert_text(point, str(page.number + 1), fontsize=10, rotate=page.rotation)


def encode(doc, opt):
    kwargs = dict(garbage=4, deflate=True, use_objstms=1, encryption=pdf.PDF_ENCRYPT_NONE)
    if opt.password:
        if len(opt.password.encode()) > 40:
            raise ValueError("Choose a password of at most 40 UTF-8 bytes.")
        rights = pdf.PDF_PERM_ACCESSIBILITY | pdf.PDF_PERM_COPY
        if opt.printing:
            rights |= pdf.PDF_PERM_PRINT | pdf.PDF_PERM_PRINT_HQ
        if opt.editing:
            rights |= (
                pdf.PDF_PERM_MODIFY
                | pdf.PDF_PERM_ANNOTATE
                | pdf.PDF_PERM_FORM
                | pdf.PDF_PERM_ASSEMBLE
            )
        kwargs.update(
            encryption=pdf.PDF_ENCRYPT_AES_256,
            permissions=rights,
            owner_pw=secrets.token_hex(16),
            user_pw=opt.password,
        )
    return doc.tobytes(**kwargs)


def render(docs, group, opt):
    with compose(docs, group) as doc:
        prepare(doc, opt)
        best = encode(doc, opt)
        if opt.adaptive:
            from pdfolio import vision

            vision.optimise(doc, opt.adaptive)
            trial = encode(doc, opt)
            if len(trial) < len(best) and vision.preserves_pages(
                best, trial, opt.adaptive, opt.password
            ):
                return trial
            return best
        choices = [(opt.dpi, opt.quality)] if opt.dpi else []
        if opt.limit:
            choices = [(240, 88), (180, 82), (144, 76), (110, 65), (90, 55), (72, 45)]
        for dpi, quality in choices:
            if opt.limit and len(best) <= opt.limit:
                break
            with pdf.open(stream=doc.tobytes(encryption=pdf.PDF_ENCRYPT_NONE)) as trial:
                trial.rewrite_images(
                    dpi_threshold=dpi + 1,
                    dpi_target=dpi,
                    quality=quality,
                    bitonal=False,
                )
                data = encode(trial, opt)
                if len(data) < len(best):
                    best = data
        if opt.limit and len(best) > opt.limit:
            raise ValueError(
                f"Cannot reach this limit. Best result {len(best) / 1e6:.2f} MB. Increase the limit or split the document."
            )
        return best


def tessdir():
    paths = [
        os.getenv("TESSDATA_PREFIX"),
        Path(__file__).resolve().parent.parent / "tessdata",
        "/opt/homebrew/share/tessdata",
        "/usr/local/share/tessdata",
        "/usr/share/tesseract-ocr/5/tessdata",
        "/usr/share/tessdata",
        Path(os.getenv("PROGRAMFILES", "C:/Program Files")) / "Tesseract-OCR/tessdata",
    ]
    return next(
        (Path(p) for p in paths if p and Path(p).is_dir() and list(Path(p).glob("*.traineddata"))),
        None,
    )


def has_english():
    folder = tessdir()
    return bool(folder and (folder / "eng.traineddata").is_file())


def recognise(pix, lang="eng"):
    """OCR a picture into a one-page PDF with a searchable text layer."""
    return pdf.open(stream=pix.pdfocr_tobytes(language=lang, tessdata=str(tessdir())))


def flatten(page, boxes=(), lang=None):
    # Build a new document solely from visible pixels. No underlying text,
    # cropped content, links or source objects survive redaction.
    if page.rect.get_area() * (200 / 72) ** 2 > 60000000:
        raise ValueError("Page too large for 200 dpi rendering.")
    pix = page.get_pixmap(dpi=200, alpha=False)
    for box in boxes:
        rect = (
            pdf.Rect(box) * pdf.Matrix(pix.width / page.rect.width, pix.height / page.rect.height)
        ).irect
        if rect.is_empty or not pix.set_rect(rect, (0, 0, 0)):
            raise ValueError("Invalid redaction area.")
    if lang:
        return recognise(pix, lang)
    out = pdf.open()
    out.new_page(width=page.rect.width, height=page.rect.height).insert_image(
        page.rect, stream=pix.tobytes("png")
    )
    return out


def findings(doc, progress=None):
    problems = []

    def add(label, rows=()):
        problems.append((label, list(rows)))

    if not (doc.metadata.get("title") or "").strip():
        add("Missing document title")
    if not language(doc).strip():
        add("Missing document language")
    if doc.xref_get_key(doc.pdf_catalog(), "StructTreeRoot")[0] == "null":
        add("No document tag tree")
    if doc.metadata.get("author") or doc.metadata.get("creator") or doc.get_xml_metadata():
        add("Author, creator or XMP metadata present")
    if doc.embfile_count():
        add(f"{doc.embfile_count()} embedded files")
    if doc.get_sigflags() > 0:
        add("Signature fields detected. Export can invalidate signatures.")
    figures = headings = scripts = 0
    for x in range(1, doc.xref_length()):
        obj = doc.xref_object(x)
        if re.search(r"/JavaScript\b|/JS\b", obj):
            scripts += 1
        if re.search(r"/S\s*/Figure\b", obj):
            kind, alt = doc.xref_get_key(x, "Alt")
            if kind != "string" or not alt.strip():
                figures += 1
        if re.search(r"/S\s*/H[1-6]?\b", obj):
            headings += 1
    if scripts:
        add(f"Possible JavaScript in {scripts} objects")
    if figures:
        add(f"{figures} figure tags without direct alt text")
    if not headings:
        add("No standard heading tags detected")
    seen = {}
    groups = {
        label: []
        for label in [
            "Possibly blank",
            "No extractable text · OCR candidates",
            "Annotations",
            "Attached files",
            "High-resolution images",
            "Possible low text contrast",
        ]
    }
    for i, page in enumerate(doc):
        if progress:
            progress(i)
        pix = page.get_pixmap(matrix=pdf.Matrix(420 / max(page.rect), 420 / max(page.rect)))
        samples = pix.samples
        if min(samples) > 245:
            groups["Possibly blank"].append(i)
        elif not page.get_text().strip():
            groups["No extractable text · OCR candidates"].append(i)
        digest = (pix.width, pix.height, hashlib.sha256(samples).digest())
        if digest in seen:
            add(f"Visual match with page {seen[digest] + 1}", [i])
        else:
            seen[digest] = i
        kinds = [a.type[0] for a in page.annots()]
        if kinds:
            groups["Annotations"].append(i)
        if pdf.PDF_ANNOT_FILE_ATTACHMENT in kinds:
            groups["Attached files"].append(i)
        if any(
            im["width"] * 72 > 300 * max(1, pdf.Rect(im["bbox"]).width)
            for im in page.get_image_info()
        ):
            groups["High-resolution images"].append(i)
        for span in page.get_texttrace():
            if span["type"] == 3 or len(span["color"]) not in (1, 3):
                continue
            r, g, b = span["color"] if len(span["color"]) == 3 else span["color"] * 3
            if 0.46 < 0.213 * r + 0.715 * g + 0.072 * b < 0.99:
                groups["Possible low text contrast"].append(i)
                break
    for label, rows in groups.items():
        if rows:
            add(label, rows)
    return problems


def validate(doc, executable, profile):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "check.pdf"
        doc.save(str(path), encryption=pdf.PDF_ENCRYPT_NONE)
        run = subprocess.run(
            [executable, "--format", "text", "-f", profile, str(path)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        result = (run.stdout + "\n" + run.stderr).strip()
        if not result:
            raise ValueError("No validation report returned.")
        return result


def sign_copy(executable, source, target, certificate, passphrase):
    # pyHanko reads its passfile from stdin. Never write a password to a file or argv.
    with pdf.open(source) as doc:
        if doc.needs_pass or doc.metadata.get("encryption"):
            raise ValueError("This signing workflow requires an unencrypted PDF.")
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        output = Path(folder) / "signed.pdf"
        run = subprocess.run(
            [
                executable,
                "sign",
                "addsig",
                "--field",
                "PDFolio" + secrets.token_hex(5),
                "pkcs12",
                "--passfile",
                "-",
                str(source),
                str(output),
                str(certificate),
            ],
            input=(passphrase + "\n").encode(),
            capture_output=True,
            timeout=120,
        )
        if run.returncode or not output.exists():
            raise ValueError(
                "Signing failed. Check the certificate, passphrase and pyHanko CLI installation."
            )
        with pdf.open(output) as doc:
            if doc.get_sigflags() <= 0:
                raise ValueError("No signature field found in the result.")
        with target.open("xb") as dest:
            dest.write(output.read_bytes())
