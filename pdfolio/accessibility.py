"""Reviewable PDF structure repairs. Never set a PDF/UA conformance identifier."""

from dataclasses import dataclass, field
import re
from xml.etree import ElementTree as ET

import pymupdf as pdf
from pypdf.generic import (
    ContentStream,
    DecodedStreamObject,
    NameObject,
    NumberObject,
    DictionaryObject,
)

from pdfolio import studio

ROLES = ("P", "H1", "H2", "H3", "H4", "H5", "H6")
SHOW = {b"Tj", b"TJ", b"'", b'"'}


@dataclass
class Tag:
    page: int | None
    role: str
    label: str
    box: tuple | None = None
    alt: str = ""
    ref: int = 0
    start: int = 0
    end: int = 0
    suggested: str = "P"
    manual_role: bool = False
    original: str = ""
    original_alt: str = ""


@dataclass
class Plan:
    existing: bool
    tags: list[Tag] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    unsupported: list[int] = field(default_factory=list)
    decorative: list[Tag] = field(default_factory=list)


def _refs(doc, xref, key):
    kind, value = doc.xref_get_key(xref, key)
    if kind not in ("xref", "array"):
        return []
    return [int(x) for x in re.findall(r"(\d+)\s+\d+\s+R\b", value)]


def _existing(doc, plan):
    pages = {page.xref: page.number for page in doc}
    pending = [(n, None) for n in _refs(doc, doc.pdf_catalog(), "StructTreeRoot")]
    seen = set()
    while pending:
        ref, index = pending.pop()
        if ref in seen:
            continue
        seen.add(ref)
        loc = _refs(doc, ref, "Pg")
        if loc:
            index = pages.get(loc[0])
        children = _refs(doc, ref, "K")
        pending.extend((child, index) for child in reversed(children))
        name = doc.xref_get_key(ref, "S")[1].lstrip("/")
        if name not in (*ROLES, "H", "Figure"):
            continue
        alt = doc.xref_get_key(ref, "Alt")
        desc = alt[1] if alt[0] == "string" else ""
        label = next(
            (
                doc.xref_get_key(ref, k)[1]
                for k in ["T", "ActualText"]
                if doc.xref_get_key(ref, k)[0] == "string"
            ),
            None,
        )
        plan.tags.append(
            Tag(
                index,
                name,
                label or f"Existing {name} · object {ref}",
                alt=desc,
                ref=ref,
                original=name,
                original_alt=desc,
            )
        )
    # Match simple marked content by page and MCID, never by position in the tree.
    mapped = {}
    for tag in plan.tags:
        kind, mcid = doc.xref_get_key(tag.ref, "K")
        if tag.page is None or kind != "int":
            continue
        if tag.page not in mapped:
            try:
                mapped[tag.page] = _marked_content(doc[tag.page], plan.decorative)
            except Exception:
                # Unusual content streams can still have editable structure elements.
                mapped[tag.page] = {}
        match = mapped[tag.page].get(int(mcid))
        if match and (match.role == "Figure") == (tag.role == "Figure"):
            tag.label, tag.box = match.label, match.box
    if not plan.tags:
        plan.warnings.append(
            "No supported indirect paragraph, heading or figure tags were found. The existing structure is preserved."
        )


def operations(page):
    source = DecodedStreamObject()
    source.set_data(page.read_contents())
    return ContentStream(source, None, forced_encoding="bytes").operations


def _marked_content(page, decorative):
    ops = operations(page)
    result = {}
    for tag in _page_tags(page, ops):
        if tag.start == 0 or tag.end + 1 >= len(ops):
            continue
        args, op = ops[tag.start - 1]
        if ops[tag.end + 1][1] != b"EMC":
            continue
        if op == b"BMC" and args == ["/Artifact"] and tag.role == "Figure":
            decorative.append(tag)
        if op != b"BDC" or len(args) != 2:
            continue
        if isinstance(args[1], dict) and "/MCID" in args[1]:
            result[int(args[1]["/MCID"])] = tag
    return result


def _page_tags(page, marked_ops=None):
    if (
        page.get_xobjects()
        or page.get_links()
        or list(page.widgets())
        or list(page.annots())
    ):
        raise ValueError("forms, links or annotations")
    spans = []
    start = None
    shown = False
    for i, (args, op) in enumerate(
        operations(page) if marked_ops is None else marked_ops
    ):
        if op == b"INLINE IMAGE" or (
            marked_ops is None and op in (b"BMC", b"BDC", b"EMC", b"DP", b"MP")
        ):
            raise ValueError("marked content or inline images")
        if op == b"BT":
            if start is not None:
                raise ValueError("nested text")
            start = i
            shown = False
        elif op in SHOW:
            if start is None:
                raise ValueError("text outside a text object")
            shown = True
        elif op == b"ET":
            if start is None:
                raise ValueError("unpaired text object")
            if shown:
                spans.append((start, i, "P"))
            start = None
        elif op == b"Do":
            if start is not None:
                raise ValueError("nested image")
            spans.append((i, i, "Figure"))
    if start is not None:
        raise ValueError("incomplete text")
    texts = page.get_texttrace()
    images = page.get_image_info()
    if sum(r == "Figure" for _, _, r in spans) != len(images):
        raise ValueError("ambiguous image mapping")
    if sum(r == "P" for _, _, r in spans) != len(texts):
        raise ValueError("complex text runs")
    texts = iter(texts)
    images = iter(images)
    result = []
    for begin, end, role in spans:
        if role == "Figure":
            image = next(images)
            box = image["bbox"]
            label = f"Image · {image['width']} × {image['height']}"
            suggested = role
        else:
            span = next(texts)
            box = span["bbox"]
            label = "".join(
                chr(c[0]) for c in span["chars"] if 0 <= c[0] <= 0x10FFFF
            ).strip()
            size = span["size"]
            suggested = (
                ("H1" if size >= 22 else "H2" if size >= 16 else "P")
                if len(label) < 130 and label
                else "P"
            )
        result.append(
            Tag(
                page.number,
                role,
                label or "Text",
                tuple(pdf.Rect(box) * page.rotation_matrix),
                start=begin,
                end=end,
                suggested=suggested,
            )
        )
    return result


def inspect(doc, progress=None):
    plan = Plan(doc.xref_get_key(doc.pdf_catalog(), "StructTreeRoot")[0] != "null")
    if plan.existing:
        _existing(doc, plan)
        return plan
    for page in doc:
        if progress:
            progress(page.number)
        try:
            tags = _page_tags(page)
        except Exception as exc:
            plan.unsupported.append(page.number)
            plan.warnings.append(f"Page {page.number + 1} · {str(exc)[:85]}")
            continue
        plan.tags.extend(tags)
    if plan.unsupported:
        plan.tags.clear()
        plan.warnings.insert(
            0,
            "Automatic tagging is unavailable for this layout. Edit document properties here and tag the source separately.",
        )
    return plan


def heading_gaps(plan):
    previous = 0
    for t in plan.tags:
        if t.role.startswith("H") and t.role != "H":
            level = int(t.role[1])
            if level > previous + 1:
                yield t
            previous = level


def suggest(plan):
    previous = 0
    for tag in plan.tags:
        if plan.existing or tag.role in ("Figure", "Artifact"):
            continue
        if tag.manual_role:
            if tag.role.startswith("H"):
                previous = int(tag.role[1])
            continue
        tag.role = tag.suggested
        if tag.role.startswith("H"):
            previous = min(previous + 1, int(tag.role[1]))
            tag.role = f"H{previous}"


def _new(doc, body):
    ref = doc.get_new_xref()
    doc.update_object(ref, body)
    return ref


def _reference(n):
    return f"{n} 0 R"


def _tag(doc, plan):
    if plan.unsupported or not any(t.role != "Artifact" for t in plan.tags):
        raise ValueError("No safe structure could be built for this document.")
    root = _new(doc, "<<>>")
    document = _new(doc, "<<>>")
    nums = []
    children = []
    by_page = {}
    for tag in plan.tags:
        by_page.setdefault(tag.page, []).append(tag)
    for page in doc:
        tags = by_page.get(page.number, [])
        if not tags:
            continue
        ops = operations(page)
        replacements = []
        parents = []
        for tag in tags:
            if tag.role == "Artifact":
                marker = ([NameObject("/Artifact")], b"BMC")
            else:
                mcid = len(parents)
                element = _new(
                    doc,
                    f"<</Type/StructElem/S/{tag.role}/P {_reference(document)}/Pg {_reference(page.xref)}/K {mcid}>>",
                )
                if tag.role == "Figure" and tag.alt.strip():
                    doc.xref_set_key(element, "Alt", pdf.get_pdf_str(tag.alt.strip()))
                parents.append(_reference(element))
                marker = (
                    [
                        NameObject("/" + tag.role),
                        DictionaryObject({NameObject("/MCID"): NumberObject(mcid)}),
                    ],
                    b"BDC",
                )
            replacements.append((tag.start, tag.end, marker))
        for start, end, marker in sorted(replacements, reverse=True):
            ops.insert(end + 1, ([], b"EMC"))
            ops.insert(start, marker)
        stream = ContentStream(None, None)
        stream.operations = ops
        ref = _new(doc, "<<>>")
        doc.update_stream(ref, stream.get_data())
        page.set_contents(ref)
        doc.xref_set_key(page.xref, "Tabs", "/S")
        if parents:
            doc.xref_set_key(page.xref, "StructParents", str(page.number))
            children.extend(parents)
            nums.append(f"{page.number} [{' '.join(parents)}]")
    tree = _new(doc, "<</Nums [" + " ".join(nums) + "]>>")
    doc.update_object(
        document,
        f"<</Type/StructElem/S/Document/P {_reference(root)}/K [{' '.join(children)}]>>",
    )
    doc.update_object(
        root,
        f"<</Type/StructTreeRoot/K [{_reference(document)}]/ParentTree {_reference(tree)}/ParentTreeNextKey {len(doc)}>>",
    )
    doc.xref_set_key(doc.pdf_catalog(), "StructTreeRoot", _reference(root))
    doc.xref_set_key(doc.pdf_catalog(), "MarkInfo", "<</Marked true>>")


def _title(doc, title):
    if title != doc.metadata.get("title"):
        doc.set_metadata(dict(doc.metadata, title=title))
        xml = doc.get_xml_metadata()
        if xml:
            if "<!DOCTYPE" in xml.upper():
                raise ValueError(
                    "Unsupported XMP metadata. Edit the title in the source document."
                )
            root = ET.fromstring(xml)
            dc = "{http://purl.org/dc/elements/1.1/}title"
            rdf = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
            lang = "{http://www.w3.org/XML/1998/namespace}lang"
            fields = list(root.iter(dc))
            if not fields:
                parent = root.find(".//" + rdf + "Description")
                if parent is None:
                    raise ValueError("No editable XMP description.")
                fields = [ET.SubElement(parent, dc)]
            for node in fields:
                alt = node.find(rdf + "Alt")
                if alt is None:
                    node.text = None
                    alt = ET.SubElement(node, rdf + "Alt")
                default = next(
                    (item for item in alt if item.get(lang) == "x-default"), None
                )
                if default is None:
                    default = ET.Element(rdf + "li", {lang: "x-default"})
                    alt.insert(0, default)
                default.text = title
            doc.set_xml_metadata(ET.tostring(root, encoding="unicode"))
    if title:
        catalog = doc.pdf_catalog()
        refs = _refs(doc, catalog, "ViewerPreferences")
        if refs:
            doc.xref_set_key(refs[0], "DisplayDocTitle", "true")
        else:
            doc.xref_set_key(catalog, "ViewerPreferences/DisplayDocTitle", "true")


def repaired(source, plan, title, language, structure=True):
    title = title.strip()
    language = language.strip()
    if (
        language
        and language != studio.language(source)
        and not re.fullmatch(r"[A-Za-z]{2,8}(?:-[a-zA-Z0-9]{1,8})*", language)
    ):
        raise ValueError("Use a language tag such as en, en-GB or fr-CA.")
    with pdf.open(stream=source.tobytes(encryption=pdf.PDF_ENCRYPT_NONE)) as out:
        _title(out, title)
        out.xref_set_key(
            out.pdf_catalog(), "Lang", pdf.get_pdf_str(language) if language else "null"
        )
        if structure:
            for tag in plan.tags:
                if tag.role not in (*ROLES, "H", "Figure", "Artifact"):
                    raise ValueError("Unsupported role")
            if plan.existing:
                for tag in plan.tags:
                    if tag.original == "Figure" and tag.alt != tag.original_alt:
                        out.xref_set_key(
                            tag.ref,
                            "Alt",
                            pdf.get_pdf_str(tag.alt.strip())
                            if tag.alt.strip()
                            else "null",
                        )
                    elif tag.role != tag.original:
                        out.xref_set_key(tag.ref, "S", "/" + tag.role)
            else:
                _tag(out, plan)
        data = out.tobytes(garbage=1, deflate=True)
    result = pdf.open(stream=data)
    if structure and not plan.existing:
        for a, b in zip(source, result):
            scale = min(1, 1800 / max(a.rect.width, a.rect.height))
            matrix = pdf.Matrix(scale, scale)
            if (
                a.get_text() != b.get_text()
                or a.get_pixmap(matrix=matrix).digest
                != b.get_pixmap(matrix=matrix).digest
            ):
                result.close()
                raise ValueError(
                    f"Page {a.number + 1} changed during tagging. Save properties only instead."
                )
    return result
