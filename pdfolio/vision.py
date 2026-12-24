"""Local image analysis. Coordinates in this module refer to the displayed page."""

import cv2 as cv
import numpy as np
import pymupdf as pdf

cv.setNumThreads(2)


def pixels(page, side=600, dpi=None):
    factor = dpi / 72 if dpi else side / max(page.rect.width, page.rect.height)
    if page.rect.get_area() * factor**2 > 36000000:
        raise ValueError("Page too large to restore safely. Crop first.")
    pix = page.get_pixmap(matrix=pdf.Matrix(factor, factor), alpha=False)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)


def gray(rgb):
    return cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)


def skew(g):
    # Estimate the angle shared by horizontal baselines, ignoring vertical rules.
    mask = cv.threshold(g, 0, 255, cv.THRESH_BINARY_INV + cv.THRESH_OTSU)[1]
    joined = cv.morphologyEx(
        mask, cv.MORPH_CLOSE, np.ones((1, max(5, g.shape[1] // 60)), np.uint8)
    )
    lines = cv.HoughLinesP(
        cv.Canny(joined, 50, 120),
        1,
        np.pi / 720,
        30,
        minLineLength=max(30, g.shape[1] // 7),
        maxLineGap=12,
    )
    if lines is None:
        return 0.0
    angles = [
        np.degrees(np.arctan2(y2 - y, x2 - x))
        for x, y, x2, y2 in lines[:, 0]
        if x2 > x and abs(y2 - y) < 0.22 * (x2 - x)
    ]
    return round(float(np.median(angles)), 2) if len(angles) >= 3 else 0.0


def fingerprint(rgb):
    g = gray(rgb)
    small = cv.resize(g, (96, 96), interpolation=cv.INTER_AREA)
    # Normalise paper tint and ignore scanner margins for duplicate candidates.
    crop = small[3:-3, 3:-3]
    ink = cv.threshold(crop, 0, 255, cv.THRESH_BINARY_INV + cv.THRESH_OTSU)[1]
    _, _, stats, _ = cv.connectedComponentsWithStats(
        (g < min(220, np.percentile(g, 90) - 32)).astype("uint8")
    )
    areas = stats[1:, cv.CC_STAT_AREA]
    blank = int(areas[areas >= 4].sum()) < max(12, g.size * 0.00012)
    dct = cv.dct(cv.resize(ink, (32, 32)).astype(np.float32))[:8, :8]
    code = int.from_bytes(np.packbits(dct > np.median(dct)).tobytes(), "big")
    return code, small, blank


def similarity(a, b):
    # Local structural similarity with an 11 pixel Gaussian window.
    x, y = a.astype("float32"), b.astype("float32")

    def mean(z):
        return cv.GaussianBlur(z, (11, 11), 1.5)

    u, v = mean(x), mean(y)
    score = ((2 * u * v + 6.5025) * (2 * (mean(x * y) - u * v) + 58.5225)) / (
        (u * u + v * v + 6.5025) * (mean(x * x) + mean(y * y) - u * u - v * v + 58.5225)
    )
    return float(np.clip(score.mean(), 0, 1))


def orientation(rgb):
    # Compare recognition of the four rotations. Abstain on weak evidence.
    from pdfolio import studio

    if not studio.tessdir() or not (studio.tessdir() / "eng.traineddata").exists():
        raise ValueError("Orientation detection requires English OCR data.")
    import re

    scores = []
    for k in range(4):
        arr = np.ascontiguousarray(np.rot90(rgb, -k))
        pix = pdf.Pixmap(pdf.csRGB, arr.shape[1], arr.shape[0], arr.tobytes(), False)
        with pdf.open(
            stream=pix.pdfocr_tobytes(tessdata=str(studio.tessdir()), language="eng")
        ) as d:
            words = re.findall(r"[a-zA-Z]{3,}", d[0].get_text().lower())
            scores.append(
                sum(
                    5
                    if word
                    in (
                        "the",
                        "and",
                        "for",
                        "from",
                        "this",
                        "with",
                        "your",
                        "are",
                        "page",
                        "date",
                        "invoice",
                    )
                    else 1
                    for word in words
                )
            )
    best = int(np.argmax(scores))
    return best * 90 if scores[best] >= max(5, sorted(scores)[-2] * 1.25) else 0


def restore(rgb, ops):
    img = rgb.copy()
    h, w = img.shape[:2]
    if "borders" in ops:
        g = gray(img)
        for edge in (
            img,
            img[::-1],
            img.transpose(1, 0, 2),
            img.transpose(1, 0, 2)[::-1],
        ):
            for line in edge[: len(edge) // 14]:
                if np.mean(line < 95) < 0.55:
                    break
                line[:] = 255
    if "deskew" in ops:
        angle = skew(gray(img))
        if abs(angle) > 0.15:
            mat = cv.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
            nw, nh = np.ceil(np.abs(mat[:, :2]) @ np.array([w, h])).astype(int)
            mat[:, 2] += [(nw - w) / 2, (nh - h) / 2]
            img = cv.warpAffine(img, mat, (nw, nh), borderValue=(255, 255, 255))
    if "shadows" in ops:
        small = cv.resize(
            img, (max(8, w // 12), max(8, h // 12)), interpolation=cv.INTER_AREA
        )
        paper = cv.GaussianBlur(cv.dilate(small, np.ones((7, 7), np.uint8)), (9, 9), 0)
        img = cv.divide(
            img, cv.resize(paper, (img.shape[1], img.shape[0])).clip(32, 255), scale=255
        )
    if "contrast" in ops:
        low, high = np.percentile(gray(img), (1, 96))
        if high - low > 25:
            img = cv.LUT(
                img,
                np.clip((np.arange(256) - low) * 255 / (high - low), 0, 255).astype(
                    "uint8"
                ),
            )
    if "noise" in ops:
        g = gray(img)
        _, labels, stats, _ = cv.connectedComponentsWithStats((g < 170).astype("uint8"))
        tiny = stats[:, cv.CC_STAT_AREA] <= 5
        tiny[0] = False
        img[tiny[labels]] = 255
    if "mono" in ops:
        img = cv.cvtColor(
            cv.adaptiveThreshold(
                gray(img), 255, cv.ADAPTIVE_THRESH_GAUSSIAN_C, cv.THRESH_BINARY, 35, 13
            ),
            cv.COLOR_GRAY2RGB,
        )
    return img


def gutter(rgb):
    g = gray(rgb)
    if g.shape[1] < 1.15 * g.shape[0]:
        return None
    profile = np.mean(g < 175, axis=0)
    a, b = int(0.44 * len(profile)), int(0.56 * len(profile))
    if not a or min(profile[:a].mean(), profile[b:].mean()) < 0.003:
        return None
    score = cv.blur(profile.reshape(1, -1), (max(3, len(profile) // 45), 1))[0]
    rank = score[a:b] + 0.04 * np.abs(np.arange(a, b) / len(profile) - 0.5)
    center = int(np.argmin(rank)) + a
    return round(center / len(profile), 3) if score[center] < 0.02 else None


def scan_page(page, ops):
    rgb = restore(pixels(page, dpi=200), ops)
    h, w = rgb.shape[:2]
    rect = pdf.Rect(0, 0, w * 72 / 200, h * 72 / 200)
    if "a4" in ops:
        rect = pdf.Rect(0, 0, 595, 842) if h > w else pdf.Rect(0, 0, 842, 595)
    out = pdf.open()
    dest = out.new_page(width=rect.width, height=rect.height)
    dest.insert_image(
        rect,
        stream=cv.imencode(".png", cv.cvtColor(rgb, cv.COLOR_RGB2BGR))[1].tobytes(),
    )
    return out


def optimise(doc, mode):
    # Avoid colour-space conversion, alpha masks, small logos and vector content.
    targets = {}
    for page in doc:
        for info in page.get_image_info(xrefs=True):
            ref = info["xref"]
            if ref:
                rect = pdf.Rect(info["bbox"])
                targets[ref] = max(targets.get(ref, 0), rect.width, rect.height)
    dpi, threshold, quality = {
        "small": (110, 0.95, 62),
        "balance": (170, 0.981, 78),
        "high": (240, 0.995, 90),
    }[mode]
    for ref, side in targets.items():
        kind, space = doc.xref_get_key(ref, "ColorSpace")
        if kind == "xref":
            space = doc.xref_object(int(space.split()[0]))
        if space != "/DeviceRGB" and "/ICCBased" not in space:
            continue
        if any(
            doc.xref_get_key(ref, k)[0] != "null"
            for k in ["Mask", "SMask", "Decode", "ImageMask", "Alternates"]
        ):
            continue
        w, h = [int(doc.xref_get_key(ref, k)[1]) for k in ("Width", "Height")]
        if not 120000 < w * h < 24000000 or side <= 0:
            continue
        orig = doc.xref_stream_raw(ref)
        if not orig:
            continue
        pix = pdf.Pixmap(doc, ref)
        if pix.n != 3 or pix.alpha:
            continue
        arr = np.frombuffer(pix.samples, np.uint8).reshape(h, w, 3)
        sample = gray(cv.resize(arr, (400, 400), interpolation=cv.INTER_AREA))
        hist = np.bincount(sample.ravel(), minlength=256) / sample.size
        # Flat colours and sharp edges indicate slides, screenshots or line art.
        if (
            np.sort(hist)[-5:].sum() > 0.70
            or np.mean(cv.Canny(sample, 80, 160) > 0) > 0.21
        ):
            continue
        ratio = min(1, max(1, side * dpi / 72) / max(w, h))
        for scale, q in [
            (ratio, quality),
            ((1 + ratio) / 2, min(96, quality + 10)),
            (1, 96),
        ]:
            resized = cv.resize(
                arr,
                (max(1, round(w * scale)), max(1, round(h * scale))),
                interpolation=cv.INTER_AREA,
            )
            ok, buf = cv.imencode(
                ".jpg",
                cv.cvtColor(resized, cv.COLOR_RGB2BGR),
                [cv.IMWRITE_JPEG_QUALITY, q],
            )
            if not ok or buf.size >= len(orig):
                continue
            trial = cv.resize(
                cv.imdecode(buf, cv.IMREAD_GRAYSCALE),
                (400, 400),
                interpolation=cv.INTER_AREA,
            )
            if similarity(sample, trial) < threshold:
                continue
            doc.update_stream(ref, buf.tobytes(), compress=False)
            for k, v in [
                ("Width", str(resized.shape[1])),
                ("Height", str(resized.shape[0])),
                ("BitsPerComponent", "8"),
                ("Filter", "/DCTDecode"),
                ("DecodeParms", "null"),
            ]:
                doc.xref_set_key(ref, k, v)
            break


def close_match(a, b):
    if np.array_equal(a, b):
        return True
    score = similarity(a, b)
    if score >= 0.943:
        return True
    if score < 0.6:
        return False
    # Refine likely fingerprint matches only. Ignore the outer scanner margins.
    for angle in (-1, 1, -2, 2, -3, 3):
        adjusted = cv.warpAffine(
            b, cv.getRotationMatrix2D((48, 48), angle, 1), (96, 96), borderValue=255
        )
        if similarity(a[4:-4, 4:-4], adjusted[4:-4, 4:-4]) > 0.936:
            return True
    return False


def preserves_pages(before, after, mode, password):
    """Reject a whole-file trial if text changed or any rendered page diverges."""
    floor = {"small": 0.93, "balance": 0.96, "high": 0.985}[mode]
    with pdf.open(stream=before) as original, pdf.open(stream=after) as candidate:
        for doc in (original, candidate):
            if doc.needs_pass and not doc.authenticate(password):
                return False
        if len(original) != len(candidate):
            return False
        for a, b in zip(original, candidate):
            if a.rect != b.rect or a.get_text() != b.get_text():
                return False
            x, y = pixels(a, 720), pixels(b, 720)
            if not np.array_equal(x, y) and (
                similarity(gray(x), gray(y)) < floor or cv.absdiff(x, y).mean() > 8
            ):
                return False
    return True
