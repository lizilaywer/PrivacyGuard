# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Find overlooked printed rows without editing the scan or replacing earlier OCR.

The caller supplies one upright BGR image block at its original scale. A local
contrast image is used only to find rows. Read their *colour* crops through the
existing recognizer. Its original detections and scores remain untouched.
"""

from dataclasses import dataclass
import math
from statistics import median

import cv2
import numpy as np

from .base import OCRResult
from .scan_lines import _box, _units


_AUTO_ROWS = 4
_DEEP_ROWS = 64
_MAX_PIXELS = 6_000_000


@dataclass
class ReadPass:
    """Auxiliary OCR in deskewed pixel coordinates. Never cache the image."""

    image: np.ndarray
    rows: list[OCRResult]
    angle: float
    limited: bool = False
    used: int = 0
    _skipped: tuple = ()

    def dividers(self, scale, origin=(0, 0)):
        """Horizontal barriers in the deskewed OCR layout, in display units."""
        return tuple((origin[1] + y/scale, origin[0] + x/scale, origin[0] + r/scale)
                     for y, x, r in self._skipped)

    def to_source(self, bounds):
        """Map a local (left, top, right, bottom) pixel box back to the input."""
        x, y, r, b = map(float, bounds)
        if not (x < r and y < b and all(math.isfinite(v) for v in (x, y, r, b))):
            raise ValueError("Invalid read bounds")
        h, w = self.image.shape[:2]
        if self.angle:
            inverse = cv2.getRotationMatrix2D((w / 2, h / 2), -self.angle, 1)
            points = np.array(((x, y), (r, y), (r, b), (x, b)))
            corners = points @ inverse[:, :2].T + inverse[:, 2]
            x, y = corners.min(axis=0)
            r, b = corners.max(axis=0)
        if r <= 0 or b <= 0 or x >= w or y >= h:
            raise ValueError("Read bounds outside the scan")
        return tuple(float(v) for v in (max(0, x), max(0, y), min(w, r), min(h, b)))


def _check(cancelled):
    if cancelled():
        raise InterruptedError()


def _measure(records):
    """Use the quadrilateral, not the 0/90/180/270 reading direction."""
    lines = []
    for row in records:
        if not getattr(row, "text", ""):
            continue
        box = getattr(row, "box", None)
        points = np.asarray(getattr(box, "source", box), dtype=float)
        if points.shape != (4, 2) or not np.isfinite(points).all():
            continue
        a, b, c, d = points
        u, v = b - a, d - a
        if math.hypot(*u) < math.hypot(*v):
            u, v = v, u
        if math.hypot(*u) < 1.8 * max(1, math.hypot(*v)):
            continue
        degrees = (math.degrees(math.atan2(u[1], u[0])) + 90) % 180 - 90
        lines.append((degrees, float(points[:, 0].min()), float(points[:, 1].mean()),
                      float(points[:, 0].max()), float(row.confidence)))
    return lines


def _interference(image, lines):
    """A spread of similar midtones plus layout evidence invites a closer look.

    An inclined heading or a stamp alone is not a reason to reject text.
    Contrast and spacing checks also work when OCR missed the overlay itself.
    """
    step = max(1, round(max(image.shape[:2]) / 720))
    small = np.ascontiguousarray(image[::step, ::step])
    g = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    h, w = g.shape
    paper = np.percentile(g[::7, ::7], 92)
    valid = cv2.inRange(g, 84, int(min(paper - 19, 230)))
    valid[cv2.morphologyEx(g, cv2.MORPH_GRADIENT, None) > 32] = 0
    freq = cv2.calcHist([g], [0], valid, [256], [0, 256]).ravel()
    counts = np.convolve(freq, np.ones(13), mode="same")
    peak = int(np.argmax(counts))
    if counts[peak] < .0035 * w * h:
        return False
    colour = cv2.bitwise_and(valid, cv2.inRange(g, peak - 10, peak + 10))
    n, _, stats, _ = cv2.connectedComponentsWithStats(colour)
    if not 4 <= n < 2800:
        return False
    x, y, width, height, mass = stats[1:].T
    good = ((mass > 20) & (mass < .06 * w * h) & (width > 4) & (height > 4)
            & (width < .68 * w) & (height < .65 * h) & (x > 0) & (y > 0))
    if np.count_nonzero(good) < 3 or not .003 < mass[good].sum() / (w * h) < .19:
        return False
    spread_x = ((x + width)[good].max() - x[good].min()) / w
    spread_y = ((y + height)[good].max() - y[good].min()) / h
    body = [a for a, *_ in lines if abs(a) < 10]
    direction = median(body) if len(body) >= 2 else None
    slant = direction is not None and any(12 < abs(a - direction) < 68 for a, *_ in lines)
    return bool(spread_x > .36 and spread_y > (.20 if slant else .30))


def _contrast(image, size):
    g = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
    return cv2.divide(g, cv2.morphologyEx(g, cv2.MORPH_CLOSE, kernel), scale=255)


def _tilt(details):
    """Maximize the concentration of ink in rows over small residual angles."""
    h, w = details.shape
    ink = (details < 180).ravel()
    total = np.count_nonzero(ink)
    if total < 100 or total > .45 * ink.size:
        return 0.
    # At most 16k sampled points, with no full-page int64 coordinate arrays.
    stride = max(1, total // 8000)
    sample = []
    seen = 0
    for i in range(0, ink.size, 256_000):
        part = np.flatnonzero(ink[i:i + 256_000])
        sample.append(i + part[-seen % stride::stride])
        seen += len(part)
    y, x = np.divmod(np.concatenate(sample), w)

    def score(angle):
        shifted = y + (w / 2 - x) * math.tan(math.radians(angle)) + w
        base = shifted.astype(np.int32)
        frac = shifted - base
        bins = np.bincount(base, weights=1 - frac, minlength=h + 2*w)
        bins += np.bincount(base + 1, weights=frac, minlength=h + 2*w)
        density = np.convolve(bins, (1, 2, 3, 4, 3, 2, 1))
        return float((density * density).sum())

    coarse = max(np.arange(-2.4, 2.401, .4), key=score)
    best = max(np.arange(coarse - .24, coarse + .25, .06), key=score)
    return round(float(best), 2) if score(best) > 1.01 * score(0) else 0.


def _rulings(image, ink):
    # A high-resolution glyph stem can itself be over 40 pixels tall.
    length = max(37, min(85, int(max(ink.shape) / 30) | 1))
    bars = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((length, 1), np.uint8))
    # Normalization can flatten a thick grey cell border entirely. Also
    # require a split at a sustained dark-to-light edge in the original.
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    edge = (cv2.subtract(gray[:, 2:], gray[:, :-2]) > 48).astype(np.uint8)
    edge = cv2.morphologyEx(edge, cv2.MORPH_CLOSE, np.ones((3, 1), np.uint8))
    # A repeated glyph column can have its edges connected by the previous
    # close. Real dividers also have a continuous dark interior.
    long = np.ones((length + 10, 1), np.uint8)
    interior = cv2.morphologyEx((gray[:, :-2] < 180).astype(np.uint8), cv2.MORPH_OPEN, long)
    bars[:, 1:-1] |= interior & cv2.morphologyEx(edge, cv2.MORPH_OPEN, long)
    return bars


def _bands(details, deep, image, observed, *, short=False):
    """Split at gutters and vertical rulings before asking OCR to read a row."""
    w = details.shape[1]
    if short:
        # A long upright handwriting stroke may be as tall as a printed cell.
        # Split only at sustained rulings, and keep delicate pen strokes.
        ink = (details < min(226, int(np.median(details[::5, ::5])) - 25)).astype(np.uint8)
        bars = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((max(81, len(ink)//12 | 1), 1), np.uint8))
    else:
        ink = (details < (195 if deep else 207)).astype(np.uint8)
        bars = _rulings(image, ink)
    # A skewed or compressed table rule has a jagged one-to-three pixel
    # fringe. Keep that fringe out of the first / last glyph measurement.
    # This only affects row discovery; read the unaltered colour crop.
    margin = max(1, min(4, round(max(ink.shape) / 440)))
    border = cv2.dilate(bars, np.ones((1, 2 * margin + 1), np.uint8))
    ink = cv2.subtract(ink, border)
    count = ink.sum(axis=1)
    if short:
        active = (count >= 2).astype(np.uint8)[:, None]
        active = cv2.morphologyEx(active, cv2.MORPH_CLOSE, np.ones((5, 1), np.uint8)).ravel().astype(bool)
    elif deep:
        active = count > max(9, w * .023)
    else:
        # Spread-out print occasionally contains an internal blank scanline.
        density = cv2.GaussianBlur(count.astype(np.float32)[:, None], (1, 9), 1.8).ravel()
        active = density > max(7, .017 * w, np.percentile(density, 90) * .195)
        active = cv2.morphologyEx(active.astype(np.uint8)[:, None], cv2.MORPH_CLOSE,
                                  np.ones((6, 1), np.uint8)).ravel().astype(bool)
    starts = np.flatnonzero(active & np.r_[True, ~active[:-1]])
    ends = np.flatnonzero(active & np.r_[~active[1:], True]) + 1
    for y, bottom in zip(starts.tolist(), ends.tolist()):
        height = bottom - y
        if not 9 <= height <= 76:
            continue
        strip = ink[y:bottom]
        xs = np.flatnonzero(strip.sum(axis=0) > (0 if short else 1))
        if len(xs) < 3:
            continue
        rulings = np.flatnonzero(bars[y:bottom].any(axis=0))
        gutters = np.flatnonzero(np.diff(xs) > (1.4 if deep else 1.) * height) + 1
        cuts = np.unique(np.r_[0, gutters, np.searchsorted(xs, rulings), len(xs)])
        for lo, hi in zip(cuts, cuts[1:]):
            left, right = int(xs[lo]), int(xs[hi-1]) + 1
            # Keep short labels as barriers, even if they cannot be reread.
            if right - left >= height * .4 and len(observed) < 512:
                observed.append(((y + bottom) / 2, left, right))
            if not (1.25 if short else 3) * height < right - left < 60 * height:
                continue
            if not (.025 if short else .04) < strip[:, left:right].mean() < .67:
                continue
            pad = 1 if short else 0
            yield max(0, left - 1), max(0, y-pad), min(w, right + 1), min(len(ink), bottom+pad)


def _priority(rect, lines):
    """Prefer a missed row, then incomplete and low-confidence detections."""
    x, y, r, b = rect
    near = [(min(r, right) - max(x, left), conf) for angle, left, cy, right, conf in lines
            if abs(angle) < 12 and abs(cy - (y+b)/2) < .40*(b-y) and left < r and x < right]
    if not near:
        return 0.
    width, conf = max(near)
    fill = width / (r - x)
    if conf >= .95 and fill >= .89:
        return None
    return fill * conf


def _gap_barriers(details, boxes):
    """Catch a short intervening label below the page-wide row threshold."""
    for i, (x, y, right, bottom) in enumerate(boxes):
        height = bottom - y
        for left, top, _, end in boxes[i+1:]:
            # Only inspect plausible wrap neighbors, within the same column.
            if top - y > 2.3 * height:
                break
            size = min(height, end - top)
            if top - bottom < .45 * size or abs(x-left) > 3 * height or right <= left:
                continue
            # Trim a pixel on both sides to ignore fringing from the two rows.
            # Require ink across both axes, not just a scan streak or speck.
            gap = details[bottom+1:top-1, left:right] < 195
            if np.count_nonzero(gap.sum(axis=1) >= 2) < max(4, .36 * size):
                continue
            xs = np.flatnonzero(gap.sum(axis=0) >= 2)
            if len(xs) >= 3 and xs[-1] - xs[0] + 1 >= .4 * size:
                yield (bottom + top) / 2, left + int(xs[0]), left + int(xs[-1]) + 1


def _barriers(result, observed, lines):
    """A suppressed row must not turn nonadjacent lines into a wrapped word."""
    if len(result.rows) < 2:
        return ()
    kept = [(*row.box[0], *row.box[2]) for row in result.rows]
    first, last = kept[0][1], kept[-1][3]
    # In quick mode, a well-read first-pass row is intentionally not in the
    # short list. It may also be missing in the projected ink layout.
    observed.extend((cy, left, right) for angle, left, cy, right, _ in lines if abs(angle) < 12)
    return tuple((cy, left, right) for cy, left, right in observed
                 if first < cy < last and not any(
                     y <= cy <= b and left < r and right > x for x, y, r, b in kept))


def _read(result, boxes, recognize, cancelled):
    for start in range(0, len(boxes), 6):
        _check(cancelled)
        batch = boxes[start:start+6]
        # Copy even when no deskew was necessary. Never pass the source (or
        # a mutable slice of it) to the recognizer.
        crops = [
            cv2.copyMakeBorder(result.image[y:b, x:r], 2, 2, 2, 2, cv2.BORDER_CONSTANT, value=(255,)*3)
            for x, y, r, b in batch
        ]
        result.used += len(crops)
        texts = recognize(crops)
        _check(cancelled)
        if len(texts) != len(batch):
            raise ValueError("Incomplete row recognition")
        for rect, (text, confidence) in zip(batch, texts):
            text = text.strip()
            x, y, r, b = rect
            if (not .90 <= confidence <= 1 or not 2 <= len(text) <= 140
                    or "□" in text or "\ufffd" in text
                    or not .52 < (r - x) / (_units(text) * (b - y)) < 1.85):
                result.limited = True
                continue
            result.rows.append(OCRResult(text, _box(rect), [], float(confidence), "rapidocr", 0))


def read_interference(image, records, engine, cancelled, *, deep=False, max_rows=None, enhance=None):
    """Return an auxiliary pass, or None when the inexpensive gate found no reason.

    Only call inside OCR on an upright block, never during document opening.
    A deep pass is user-requested and does not depend on detector success.
    The caller owns the cumulative page budget and confirmation of matches.
    The opt-in enhancement pass reuses this layout and its barriers for
    uncertain or missing rows, including short words, on ordinary paper.
    """
    _check(cancelled)
    result = ReadPass(image, [], 0.)
    if image.ndim != 3 or image.shape[2] != 3 or image.dtype != np.uint8:
        result.limited = True
        return result if deep else None
    h, w = image.shape[:2]
    if min(h, w) < 56 or h * w > _MAX_PIXELS or max(h, w) > 8192:
        result.limited = True
        return result if deep else None
    lines = []
    if not deep:
        lines = _measure(records[:512]) if records else []
        if enhance is None and not _interference(image, lines):
            return None
    limit = _DEEP_ROWS if deep else (6 if enhance is not None else _AUTO_ROWS)
    if max_rows is not None:
        limit = min(limit, max(0, int(max_rows)))
    recognize = getattr(engine, "recognize_lines", None)
    if not limit or not callable(recognize):
        result.limited = True
        return result
    _check(cancelled)
    details = (cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if enhance is not None
               else _contrast(image, 5 if deep else 7))
    if deep:
        angle = _tilt(details)
        _check(cancelled)
        if angle:
            matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1)
            result.image = cv2.warpAffine(image, matrix, (w, h), flags=cv2.INTER_CUBIC,
                                          borderValue=(255,)*3)
            result.angle = angle
            details = _contrast(result.image, 5)
    _check(cancelled)
    candidates, observed = [], []
    for rect in _bands(details, deep, result.image, observed, short=enhance is not None):
        rank = 0. if deep else _priority(rect, lines)
        if rank is not None:
            candidates.append((rank, rect))
        if len(candidates) > (limit if deep else 256):
            result.limited = True
            break
    if not deep:
        candidates.sort(key=lambda item: item[0])
    remaining = 2_000_000 if deep else 280_000
    boxes = []
    for _, rect in candidates:
        x, y, r, b = rect
        pixels = (r - x + 4) * (b - y + 4)
        if len(boxes) >= limit or pixels > remaining:
            result.limited = True
            continue
        boxes.append(rect)
        remaining -= pixels
    _check(cancelled)
    boxes.sort(key=lambda rect: (rect[1], rect[0]))
    observed.extend(_gap_barriers(details, boxes))
    if enhance is not None:
        # Measure partial words on a private, contrast-rescaled plane. Never
        # use the thickened OCR input for final geometry or preview.
        for x, y, r, b in boxes:
            roi = details[y:b, x:r]
            if int(roi.min()) > 100 and np.ptp(roi) >= 25:
                cv2.normalize(roi, roi, 0, 255, cv2.NORM_MINMAX)
        # Keep the worker's BGR contract without a second full-colour buffer.
        result.image = np.broadcast_to(details[:, :, None], image.shape)
    del details

    def enhanced_rows(crops):
        # _read supplies isolated copies. Only these copies may be modified.
        prepared = [enhance(crop) for crop in crops]
        _check(cancelled)
        return recognize(prepared)

    _read(result, boxes, enhanced_rows if enhance is not None else recognize, cancelled)
    result._skipped = _barriers(result, observed, lines)
    return result
