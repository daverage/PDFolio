"""Allowlisted offline actions. Examples, search and parsing use the same catalogue."""

import difflib
import re

# First phrase is the clickable example. Alternatives are accepted verbatim.
GROUPS = {
    "Check and review": {
        "tools": "What can you do|help|tools|browse tools|show commands|commands|list features",
        "repair": "Fix accessibility issues|fix accessibility|make accessible|make this accessible|make this document accessible|make this pdf accessible|make my pdf accessible|auto tag pdf|add tags|edit alt text|edit alternative text|edit heading levels|edit reading order|repair accessibility|suggest accessibility fixes",
        "access": "Check for accessibility issues|accessibility|accessibility check|accessibility report|are there any accessibility issues|check accessibility|accessibility audit|accessibility checker|run an accessibility check|audit accessibility|run accessibility checks|a11y|screen reader issues|check tags|check contrast|check headings|check alt text|missing alt text|alternative text",
        "health": "Check document health|document health|health check|inspect document|check for issues|health report",
        "ua": "Validate PDF/UA|pdf/ua|check pdf/ua|verapdf|pdf ua validation",
        "healthreport": "Save health report|export health report|export accessibility report|save accessibility report",
        "order": "Show reading order|reading order|screen reader preview|text order|check reading order",
        "read": "Read extracted text|show text|read text",
        "review": "Analyse document|review|suggest improvements|show findings|review pages|analyse",
        "findblank": "Find blank pages|show blank pages|check for blank pages",
        "duplicates": "Find duplicates|find duplicate pages|show duplicate pages|remove duplicates|delete duplicates|remove duplicate pages|check for duplicates",
        "orient": "Check orientation|detect rotation|find upside down pages|fix orientation",
        "compare": "Compare PDFs|compare versions|compare documents|compare",
        "summary": "Summarise document|summarise|summary|show keywords|extract keywords|suggest title|summarise this pdf",
        "report": "Save analysis|export report|save report|export analysis",
    },
    "Convert and extract": {
        "word": "Convert to Word|word|docx|convert pdf to word|pdf to word|pdf to docx|export to word|save as word|convert to docx",
        "excel": "Convert to Excel|excel|xlsx|convert pdf to excel|pdf to excel|pdf to xlsx|export to excel|save as excel|extract tables|convert to xlsx",
        "text": "Extract text|extract plain text|plain text|export text|save text|save as text|convert to text|pdf to text|txt|extract text from pdf",
        "images": "Extract images|extract pictures|extract all images|extract photos|save images|export images|extract images from pdf",
    },
    "Files and workspace": {
        "add": "Add files|add images|open pdf|import images|merge pdfs|combine documents|merge files|merge|join pdfs|convert images to pdf",
        "project": "Open project|load project|reopen project",
        "saveproject": "Save project",
        "steps": "Edit steps|edit history|reorder steps",
        "undo": "Undo|undo last change",
        "redo": "Redo",
        "preview": "Preview page|preview|zoom in|show page",
        "zoom": "Resize thumbnails|thumbnail size|zoom thumbnails",
        "select": "Select all pages|select pages",
        "odd": "Select odd pages|odd pages",
        "even": "Select even pages|even pages",
    },
    "Arrange pages": {
        "blank": "Remove blank pages|delete blank pages|remove all blank pages",
        "insert": "Insert blank page|add blank page|insert a blank page",
        "duplicate": "Duplicate page|copy page|duplicate pages|duplicate selection",
        "remove": "Remove selected pages|delete selected pages|remove pages|delete pages",
        "left": "Rotate left|rotate counterclockwise|rotate anti clockwise|rotate anticlockwise",
        "right": "Rotate right|rotate clockwise|rotate page|rotate pages|rotate",
        "half": "Rotate 180 degrees|rotate 180",
        "earlier": "Move earlier|move left|move page earlier",
        "later": "Move later|move right|move page later",
        "reverse": "Reverse pages|reverse|reverse page order|reverse order",
        "interleave": "Interleave documents|interleave|interleave two documents|alternate pages",
    },
    "Scans and sections": {
        "orientation": "Rotate upside-down pages|rotate all upside down pages|rotate upside down pages",
        "deskew": "Deskew pages|straighten pages|straighten|deskew|deskew all pages",
        "restore": "Restore scans|restore|clean scans|enhance scans|scan restoration",
        "crop": "Crop pages|crop|crop margins",
        "spread": "Split book spread|split book scan|split spreads|split two page scans",
        "ocr": "Run OCR|ocr|make searchable|make pdf searchable|recognise text|ocr scans|make this pdf searchable|make this document searchable|make scans searchable",
        "sections": "Find document boundaries|identify separate documents|suggest sections|show sections|automatic split|split and name pdfs",
        "bookmarks": "Generate bookmarks|add bookmarks|bookmarks|create bookmarks|auto bookmark",
        "bookmark": "Edit bookmark|add bookmark|remove bookmark",
        "split": "Split before selected pages|split before|split pdf|split",
        "every": "Split every N pages|split every page|split by page count|split into individual pages|split into single pages|one file per page",
        "splitbook": "Split at bookmarks|split by bookmarks|split on bookmarks",
        "extract": "Extract pages|extract selected pages|extract selection|extract",
    },
    "Privacy and security": {
        "privacy": "Find sensitive information|privacy|privacy check|privacy inspection|check privacy|detect sensitive data|check for personal information|find personal data|check for hidden text|find email addresses|find sensitive data|redact sensitive information|find phone numbers|check security|find sensitive info|find personal information|check for sensitive information|find confidential data|hide personal information|find addresses|find emails|find credit card numbers|find card numbers|check for privacy issues",
        "redact": "Redact page|redact|redaction|black out text",
        "verify": "Verify redactions|verify redaction|check redactions|verify a saved pdf",
        "sign": "Sign PDF|digitally sign|sign a finished pdf|digital signature",
        "password": "Password protect PDF|password|encrypt|encrypt pdf|add password|set password|remove password|unlock pdf|restrict printing|restrict editing|set permissions|password protection|protect pdf",
        "metadata": "Remove metadata|strip metadata|clear metadata|remove author",
        "annotations": "Remove comments|remove annotations|delete annotations",
        "attachments": "Remove attachments|remove embedded files",
        "scripts": "Remove javascript|scrub javascript|remove scripts",
    },
    "Export": {
        "export": "Export PDF|export|save pdf|save as|save document",
        "quality": "Compress PDF|compress|optimise document|optimise|reduce file size|make smaller|adaptive compression|shrink pdf|compress this pdf|reduce the file size|reduce pdf size|make this file smaller|make this pdf smaller",
        "small": "Smallest file|small file|maximum compression",
        "high": "Highest fidelity|high quality compression",
        "custom": "Custom compression|custom quality|change dpi|set compression",
        "size": "Preview export|preview quality|check file size|preview and size",
        "numbers": "Add page numbers|number pages|page numbering",
        "document": "Edit metadata|edit title|set title|edit language|change title|change language|edit document title|set document title|set document language|set language|change document language|clean up document|fix on export|edit document information",
        "suggest": "Use suggested title",
    },
}
for key, label in [
    ("shadows", "Remove shadows"),
    ("borders", "Clear dark borders"),
    ("contrast", "Increase contrast"),
    ("noise", "Remove speckles"),
    ("mono", "Black and white"),
    ("a4", "Fit A4 paper"),
]:
    GROUPS["Scans and sections"][key] = label
EXAMPLES = {
    key: phrases.split("|")[0]
    for group in GROUPS.values()
    for key, phrases in group.items()
}


def normalise(text):
    s = " ".join(text.casefold().replace("–", "-").replace("—", "-").split()).strip(
        " .?!"
    )
    s = re.sub(
        r"^(?:(?:hey |hi )?pdfolio[,]? |please |(?:can|could|would) you |i (?:want|need) to |help me |show me |i'd like to )+",
        "",
        s,
    )
    s = re.sub(r"[, ]+please$", "", s)
    for a, b in [
        ("summariz", "summaris"),
        ("analyz", "analys"),
        ("optimiz", "optimis"),
        ("recogniz", "recognis"),
        ("accessability", "accessibility"),
        ("accessiblity", "accessibility"),
        ("upside-down", "upside down"),
        ("counter-clockwise", "counterclockwise"),
    ]:
        s = s.replace(a, b)
    return s


ALIASES = {
    normalise(alias): key
    for group in GROUPS.values()
    for key, phrases in group.items()
    for alias in phrases.split("|")
}
SPAN = r"\d+(?:\s*(?:-|to|through)\s*\d+)?(?:\s*(?:,|and)\s*\d+(?:\s*(?:-|to|through)\s*\d+)?)*"
SCOPE = rf"(?:pages?\s+{SPAN}|(?:all|selected|current|first|last|odd|even|these|this) pages?|selection)"


def suggestions(text):
    query = normalise(text)
    if not query:
        return list(EXAMPLES)
    ranked = {}
    for phrase, key in ALIASES.items():
        score = difflib.SequenceMatcher(None, query[:100], phrase).ratio()
        if query in phrase:
            score += 1
        score += 0.3 * len(set(query.split()) & set(phrase.split()))
        ranked[key] = max(ranked.get(key, 0), score)
    return sorted(ranked, key=ranked.get, reverse=True)


def rows(scope, count, current, selected):
    if scope in ("selection", "selected pages", "selected page", "these pages"):
        if not selected:
            raise ValueError("Select pages in the workspace or give page numbers.")
        return set(selected)
    if scope in ("current page", "this page"):
        return {current}
    if scope == "first page":
        return {0}
    if scope == "last page":
        return {count - 1}
    if scope.startswith(("all ", "even ", "odd ")):
        return set(
            range(
                int(scope.startswith("even")),
                count,
                1 if scope.startswith("all") else 2,
            )
        )
    result = set()
    for part in re.split(r",|\band\b", re.sub(r"^pages?\s+", "", scope)):
        nums = list(map(int, re.findall(r"\d+", part)))
        if not nums or not 1 <= nums[0] <= nums[-1] <= count:
            raise ValueError(f"Choose page numbers between 1 and {count}.")
        result.update(range(nums[0] - 1, nums[-1]))
    return result


def parse_one(s):
    if s in (
        "split every page",
        "split into individual pages",
        "split into single pages",
        "one file per page",
    ):
        return "every", 1
    if re.fullmatch(
        r"(?:automatically )?(?:fix|repair|resolve|improve|automate|make|remediate|correct|add|edit|change|set) .*(?:accessibility|accessible|a11y|wcag|alt text|alternative text|heading levels|reading order|structure tags).*",
        s,
    ):
        return "repair", None
    if s in ALIASES:
        return ALIASES[s], "selection" if "selected pages" in s or s.endswith(
            " selection"
        ) else None
    if re.fullmatch(
        r"(?:check|find|show|scan|look|review|detect|locate|flag)(?: [a-z ]*)? (?:missing alt text|alt text|untagged images|alternative text|untagged figures|low contrast|contrast issues|tagging problems|heading issues|missing tags|screen reader problems)",
        s,
    ):
        return "access", None
    if re.fullmatch(
        r"(?:is |how )?(?:this |my |the )?(?:pdf|document|file)(?: is)? accessible", s
    ) or re.fullmatch(
        r"(?:check|scan|look|test|audit|review|validate|find|show|run|detect|identify|analyse|fix|assess|improve|perform) (?:[a-z0-9/ -]+ )?(?:accessibility|accessible|a11y|wcag)(?: [a-z0-9/ -]+)?",
        s,
    ):
        return "access", None
    if m := re.fullmatch(
        r"(?:compress|shrink|reduce)(?: (?:this|the|my))?(?: (?:pdf|file|document|file size))? (?:under|below|to|to under) (\d{1,4})\s*(?:mb|megabytes?)",
        s,
    ):
        if not int(m[1]):
            raise ValueError("Use a positive MB target.")
        return "compress", int(m[1])
    if m := re.fullmatch(
        r"split(?: (?:this )?(?:pdf|document))? every (\d+) pages?", s
    ):
        return "every", int(m[1])
    if m := re.fullmatch(r"move page (\d+) (before|after|to) (?:page )?(\d+)", s):
        return "move", (int(m[1]), m[2], int(m[3]))
    s = re.sub(r"^(?:help me |i need you to |would you mind |could we |can we )", "", s)
    s = re.sub(
        r"^(?:delete|remove) all (?:of )?the blank pages$", "remove blank pages", s
    )
    s = re.sub(r"\b(?:my|the|this) (pdf|document|file)\b", r"\1", s)
    if s in ALIASES:
        return ALIASES[s], "selection" if "selected pages" in s or s.endswith(
            " selection"
        ) else None
    if m := re.fullmatch(
        r"(?:check|find|look|scan|show|review|detect|identify|search)(?: (?:pdf|document|file))?(?: for)? (.+)",
        s,
    ):
        for verb in ("find ", "check ", "show ", ""):
            if verb + m[1] in ALIASES:
                name = ALIASES[verb + m[1]]
                if name in GROUPS["Check and review"] or name in (
                    "privacy",
                    "sections",
                    "verify",
                ):
                    return name, None
    if m := re.fullmatch(
        rf"(?:convert|save|export) (?:({SCOPE})|this|pdf|document|file) (?:as|to|into) (?:a |an )?(?:editable )?(word|excel|docx|xlsx|text|txt)(?: document| spreadsheet| file)?",
        s,
    ):
        return ALIASES[m[2]], m[1]
    if m := re.fullmatch(r"(?:go to|show|preview|view|open) page (\d+)", s):
        return "goto", int(m[1])
    s = re.sub(
        r"\b(?:the|my) (?=(?:first|last|current|selected|odd|even|all) pages?\b)", "", s
    )
    s = re.sub(
        r"\b(?:by )?90 degrees? (clockwise|counterclockwise|anticlockwise)$", r"\1", s
    )
    s = re.sub(r"\b(?:to the )?(left|right)$", r"\1", s)
    s = re.sub(r"\bps?\.?(?=\s*\d)", "pages ", s)
    if m := re.fullmatch(
        rf"(.+?) (?:on |from )?({SCOPE})(?: (left|right|clockwise|anticlockwise|counterclockwise|90|180|270|earlier|later)(?: degrees?)?)?",
        s,
    ):
        verb, scope, direction = m.groups()
        if verb == "rotate":
            return {
                "left": "left",
                "anticlockwise": "left",
                "counterclockwise": "left",
                "270": "left",
                "180": "half",
            }.get(direction, "right"), scope
        if verb == "move" and direction in ("earlier", "later"):
            return direction, scope
        if direction:
            return None
        name = {
            "select": "select",
            "delete": "remove",
            "remove": "remove",
            "duplicate": "duplicate",
            "copy": "duplicate",
            "extract": "extract",
            "extract images": "images",
            "extract pictures": "images",
            "extract text": "text",
            "extract tables": "excel",
            "split before": "split",
            "reverse": "reverse",
            "redact": "redact",
            "crop": "crop",
            "ocr": "ocr",
            "run ocr": "ocr",
            "restore": "restore",
            "add bookmark": "bookmark",
            "edit bookmark": "bookmark",
            "edit steps": "steps",
            "rotate left": "left",
            "rotate right": "right",
            "deskew": "straighten",
            "insert blank page after": "insert",
        }.get(verb)
        if name:
            return name, scope
    if m := re.fullmatch(
        r"(compress|optimise|shrink|summarise|protect|sign|merge|export|split) (?:pdf|document|file)",
        s,
    ):
        return {
            "compress": "quality",
            "shrink": "quality",
            "optimise": "quality",
            "summarise": "summary",
            "protect": "password",
            "sign": "sign",
            "merge": "add",
            "export": "export",
            "split": "split",
        }[m[1]], None
    return None


def command(text):
    query = normalise(text)
    if not query or len(query) > 500:
        raise ValueError("Enter a short request or choose a tool.")
    if re.search(r"\b(?:not|never|except|without|don.t|avoid)\b", query):
        raise ValueError("Describe only the actions to perform.")
    if re.fullmatch(
        r"(?:check|look|scan|audit|review|test|find|identify|are|is|assess|what|does|how|help|perform|run|show|tell|verify|can|any) .*(?:accessibility|accessible|a11y|wcag).*",
        query,
    ) and not re.search(r"\b(?:and|then)\b|[,;]", query):
        return [("access", None)]
    parts = (
        re.split(r"\s*(?:;|,(?!\s*\d)|\b(?:and then|then|and)\b(?!\s*\d))\s*", query)
        if query not in ALIASES
        else [query]
    )
    plan = []
    for part in parts:
        if not part:
            continue
        action = parse_one(part)
        if not action:
            raise ValueError("Choose a matching tool below or change your wording.")
        plan.append(action)
    if not plan:
        raise ValueError("Choose a tool or enter an action.")
    return plan
