# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Independent, review-only ink proposals in display-page coordinates.

Never change an existing mark or return recognized text. Only signature labels
use OCR and only in the absence of text rows collected by the ordinary scan.
"""

import math
import re
from typing import NamedTuple

import cv2
import numpy as np
from PyQt6.QtCore import QRectF

from privacyguard.utils.exceptions import OCRInspectionError
from .scan_orientation import ScanFrame, reading_groups, rotate_edges


_MAX_EDGE = 1400
_MAX_PROPOSALS = 16
_MAX_LABELS = 64


def _preview(image):
    height, width = image.shape[:2]
    fraction = min(1., _MAX_EDGE / max(width, height))
    if fraction == 1.:
        return image
    size = max(1, round(width * fraction)), max(1, round(height * fraction))
    return cv2.resize(image, size, interpolation=cv2.INTER_AREA)


def _page_bounds(image, scale, origin):
    h, w = image.shape[:2]
    if not math.isfinite(scale) or scale <= 0 or min(h, w) < 1:
        raise ValueError("无效扫描范围")
    return QRectF(*origin, w / scale, h / scale)


def _covered(box, rects):
    # Close repeats from different passes on the same object.
    for other in rects:
        overlap = box.intersected(other)
        if overlap.width() * overlap.height() >= .95 * box.width() * box.height():
            return True
    return False


def _seal_bounds(ink, contour, bounds):
    """Require strokes around the rim *and* inside it, with a clear outer edge."""
    x, y, w, h = bounds
    if min(w, h) < .68 * max(w, h) or len(contour) < 8:
        return None
    density = cv2.countNonZero(ink[y:y+h, x:x+w]) / (w * h)
    if not .03 < density < .58:
        return None
    hull = cv2.convexHull(contour)
    if len(hull) < 7:
        return None
    (cx, cy), (d, e), angle = cv2.fitEllipse(hull)
    if not (0 < .7 * max(d, e) <= min(d, e) and max(d, e) <= 1.4 * max(w, h)):
        return None
    pad = max(3, round(.15 * max(w, h)))
    top, left = max(0, y - pad), max(0, x - pad)
    rows, cols = np.nonzero(ink[top:y+h+pad, left:x+w+pad])
    dx, dy = cols + left - cx, rows + top - cy
    co, si = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    u, v = (co * dx + si * dy) * (2 / d), (co * dy - si * dx) * (2 / e)
    radius = np.hypot(u, v)
    rim = np.count_nonzero((radius > .93) & (radius < 1.045))
    outside = np.count_nonzero((radius > 1.045) & (radius < 1.16))
    if rim < 3 * max(1, outside):
        return None
    sectors = ((np.arctan2(v, u) * 12 / np.pi + 12).astype(int) % 24)

    def occupied(lo, hi):
        counts = np.bincount(sectors[(radius > lo) & (radius < hi)], minlength=24)
        return np.count_nonzero(counts >= max(2, .00025 * d * e))

    if occupied(.87, 1.05) < 18 or occupied(.35, .82) < 12:
        return None
    # Closing can leave part of a broken arc disconnected. Include its actual
    # ink but don't extend an incomplete seal to an invented full circle.
    inside = radius < 1.045
    xx, yy = cols[inside] + left, rows[inside] + top
    x0, y0 = min(x, int(xx.min())), min(y, int(yy.min()))
    x1, y1 = max(x+w, int(xx.max())+1), max(y+h, int(yy.max())+1)
    return x0, y0, x1-x0, y1-y0


def seal_candidates(image, scale, *, page_origin=(0., 0.), existing=(), on_issue=None):
    """Propose faint red round seals missed by the original seal detector."""
    page = _page_bounds(image, scale, page_origin)
    small = _preview(image)
    height, width = small.shape[:2]
    sx, sy = page.width() / width, page.height() / height
    blue, green, red = cv2.split(small)
    delta = cv2.subtract(red, cv2.max(blue, green))
    delta[red < 60] = 0
    found = []
    # Start with clean ink before trying weaker chroma and closing wider gaps.
    if cv2.minMaxLoc(delta)[1] < 7:
        return found
    seen = []
    for cutoff, spans in ((22, (5,)), (14, (5, 11)), (9, (5, 11)), (7, (13,))):
        ink = (delta >= cutoff).astype(np.uint8)
        if cv2.countNonZero(ink) < 64:
            continue
        for span in spans:
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (span, span))
            joined = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, kernel)
            contours, _ = cv2.findContours(joined, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for contour in contours:
                x, y, w, h = bounds = cv2.boundingRect(contour)
                if min(w, h) < 40 or max(w, h) > .46 * min(width, height):
                    continue
                if min(w * sx, h * sy) < 36:
                    continue
                extent = _seal_bounds(ink, contour, bounds)
                if not extent:
                    continue
                x, y, w, h = extent
                pad = max(2, round(.03 * max(w, h)))
                box = QRectF(page.left() + (x-pad)*sx, page.top() + (y-pad)*sy,
                             (w+2*pad)*sx, (h+2*pad)*sy).intersected(page)
                # Remember even an already covered ring. A weaker threshold can
                # join it to nearby red specks and create a spurious larger box.
                if any(r.contains(box.center()) for r in seen):
                    continue
                seen.append(box)
                if _covered(box, existing):
                    continue
                if len(found) == _MAX_PROPOSALS:
                    if on_issue is not None:
                        on_issue("淡章候选较多，本页补查未完成")
                    return found
                found.append(box)
    return found


_LABEL = re.compile(r"(?:签字|签名|签章|签收人|签署人|经办人|承办人|委托人|申请人|代理人|负责人|填表人)[）)]?[：:]?$")


def is_signature_label(text):
    compact = "".join(text.split())
    if len(compact) > 18 or not _LABEL.search(compact):
        return False
    # Bare job titles inside an ordinary paragraph are not signing boxes.
    return compact.endswith(("：", ":")) or "签" in compact


class PrintedField(NamedTuple):
    """A native PDF label has exact text bounds, including punctuation."""
    rect: QRectF
    turn: int


def _cached_labels(lines, scale):
    """Read native PDF labels or mixed_pdf.ocr_lines_sink tuples, including turns."""
    for line in lines:
        if isinstance(line, PrintedField):
            yield line.rect, line.turn, True
            continue
        if isinstance(line[0], QRectF):
            rect, text = line[:2]
            if is_signature_label(text):
                yield rect, line[2] if len(line) > 2 else 0, False
            continue
        origin, box, text = line
        if not is_signature_label(text):
            continue
        frame = origin if isinstance(origin, ScanFrame) else ScanFrame(origin)
        x, y = frame.clip[:2]
        xs, ys = zip(*box)
        rect = QRectF(x + min(xs)/scale, y + min(ys)/scale,
                      (max(xs)-min(xs))/scale, (max(ys)-min(ys))/scale)
        yield frame.page_rect(rect), frame.turn, False


def _new_labels(image, page, engine):
    if engine is None:
        raise OCRInspectionError("签字栏文字未检查")
    preview = _preview(image)
    height, width = preview.shape[:2]
    if min(height, width) < 16 or cv2.minMaxLoc(preview[:, :, 2])[0] >= 180:
        return
    records = engine.recognize(preview)
    if records is None:
        raise OCRInspectionError("签字栏文字未检查")
    for frame, group in reading_groups(records, (0, 0, width, height)):
        for row in group:
            if is_signature_label(row.text):
                xs, ys = zip(*row.box)
                yield QRectF(page.left() + min(xs)*page.width()/width,
                             page.top() + min(ys)*page.height()/height,
                             (max(xs)-min(xs))*page.width()/width,
                             (max(ys)-min(ys))*page.height()/height), frame.turn, False


def _label_edge(upright, label):
    """A rotated OCR line may include the first pen stroke in its right margin."""
    x0, y0, x1, y1 = label
    em = y1 - y0
    left = max(0, math.floor(x0))
    patch = upright[max(0, math.floor(y0)):math.ceil(y1), left:math.ceil(x1)]
    # Measure the print on the left of the label. Only move the search start
    # back into whitespace, never into the middle of a printed glyph.
    dark = patch[:, :, 2] < 180
    rows = np.flatnonzero(dark[:, :int(.65 * patch.shape[1])].any(axis=1))
    if len(rows) < .25 * em:
        return x1, em
    cutoff = max(int(.6 * patch.shape[1]), math.floor(x1 - left - 1.3 * em))
    blank = ~dark[:, cutoff:].any(axis=0)
    edges = np.flatnonzero(np.diff(np.r_[False, blank, False]))
    if edges.size:
        start, end = max(edges.reshape(-1, 2), key=lambda pair: pair[1]-pair[0])
        if end - start >= .3 * em:
            x1 = left + cutoff + (start+end)/2
    return x1, min(em, max(.55 * em, 1.24 * (rows[-1]-rows[0]+1)))


def _pen_region(upright, label, *, printed=False):
    """Search a small strip after the label. Ignore red ink, rules and type-sized print."""
    x0, y0, x1, y1 = label
    cy = (y0 + y1) / 2
    em = y1 - y0
    if not 7 <= em <= 96 or x1 - x0 < em:
        return
    x1, em = _label_edge(upright, label)
    if printed:
        x1 = label[2]
    left, top = max(0, math.ceil(x1) + 1), max(0, int(cy - 1.7 * em))
    crop = upright[top:math.ceil(cy + 1.7 * em), left:math.ceil(left + 11 * em)]
    if min(crop.shape[:2]) < 6:
        return
    blue, green, red = cv2.split(crop)
    dark = ((cv2.subtract(red, blue) < 10) & (red < 180) & (green < 180)).astype(np.uint8)
    _, _, stats, _ = cv2.connectedComponentsWithStats(dark)
    # Filter in the array to bound Python work even for a very noisy scan.
    x, y, w, h, area = stats[1:].T
    keep = ((area >= max(4, em * em * .005)) & (w >= 2) & (h >= 2)
            & (np.abs(top + y + h/2 - cy) <= 1.35 * em)
            & (w <= 9 * em) & (w <= 9 * h) & (h <= 10 * w) & (h <= 3.25 * em))
    if not keep.any():
        return
    # Reject tiny dark logos and dense squares. A signature generally spans
    # multiple characters and contains a few long freehand strokes.
    if not np.any(keep & (np.maximum(w, h) >= 1.2 * em)):
        return
    right, bottom = int((x+w)[keep].max()), int((y+h)[keep].max())
    x, y = int(x[keep].min()), int(y[keep].min())
    if x > 4 * em or right-x < 1.4 * em or bottom-y < 1.35 * em:
        return
    patch = dark[y:bottom, x:right]
    if cv2.countNonZero(patch) > .48 * patch.size:
        return
    # A connected set of empty form cells has both uninterrupted rails and
    # uprights. One horizontal line alone may just be a signature flourish.
    band = math.ceil(.35 * em)
    if (np.mean(patch[:band].any(axis=0)) > .8 and np.mean(patch[-band:].any(axis=0)) > .8
            and np.mean(patch[:, :band].any(axis=1)) > .8 and np.mean(patch[:, -band:].any(axis=1)) > .8):
        return
    pad = max(3, math.ceil(.1 * em))
    start = max(left, left+x-pad) if printed else left+x-pad
    return start, top+y-pad, left+right+pad, top+bottom+pad


def signature_candidates(image, scale, *, page_origin=(0., 0.), existing=(), lines=(),
                         ocr_engine=None, on_issue=None):
    """Propose pen strokes adjacent to a signing label. Never auto-apply these boxes.

    lines accepts PrintedField, (display QRectF, text[, reading_turn]) or mixed_pdf's
    (origin or ScanFrame, local OCR quad, text). Empty lines permit one bounded OCR.
    existing contains display-page handprint rectangles, not seal candidates.
    """
    page = _page_bounds(image, scale, page_origin)
    height, width = image.shape[:2]
    labels = _cached_labels(lines, scale) if lines else _new_labels(image, page, ocr_engine)
    found = []
    for index, (rect, turn, printed) in enumerate(labels):
        if index >= _MAX_LABELS:
            if on_issue is not None:
                on_issue("签字栏较多，本页补查未完成")
            break
        if not page.intersects(rect):
            continue
        label = rect.translated(-page.left(), -page.top())
        bounds = tuple(value * scale for value in label.getCoords())
        upright = np.rot90(image, turn // 90)
        pen = _pen_region(upright, rotate_edges(bounds, width, height, turn), printed=printed)
        if not pen:
            continue
        mapped = rotate_edges(pen, upright.shape[1], upright.shape[0], (-turn) % 360)
        x, y, x1, y1 = (v / scale for v in mapped)
        box = QRectF(x+page.left(), y+page.top(), x1-x, y1-y).intersected(page)
        # A handprint may obscure most of the name but leave a tail exposed.
        if box.isEmpty() or any(r.contains(box) for r in existing) or _covered(box, found):
            continue
        if len(found) == _MAX_PROPOSALS:
            if on_issue is not None:
                on_issue("签字候选较多，本页补查未完成")
            break
        found.append(box)
    return found
