# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Refine a horizontal OCR span at whitespace between ink strokes.

Uses only the current line's pixels, with no additional model or persistent
state. Ambiguous alignments are marked for review. If the input is unusable
the caller retains the legacy estimator and signals uncertainty to the UI.
"""

import math
import unicodedata

import cv2
import numpy as np

from .glyph_bounds import glyph_bounds
from .scan_lines import MeasuredBox


def _weights(text, variant, latin):
    half = 0.5 + variant * 0.09
    w = []
    for c in text:
        if unicodedata.east_asian_width(c) in "WF":
            v = 1.0
        elif c.isdecimal():
            v = half
        elif c.isspace():
            v = 0.50 - variant * 0.20
        elif c in ",.;:!|ilI":
            v = 0.50 - variant * 0.23
        elif c.isupper():
            v = 0.50 + latin * (0.28 if c in "MWO" else 0.17)
        elif c in "-":
            v = 0.50 - variant * 0.07
        else:
            v = 0.50 + variant * 0.03
        w.append(v)
    return np.asarray(w)


def _margin(c, terminal, weight):
    if terminal and c in "）】》」』":
        return 0.55
    if c in "。，、；：":
        return (0.57 if c in "：；" else 0.65) if terminal else 0.14
    if c.isspace():
        return weight
    if c == "1" and not terminal:
        return 0.13
    return 0.065


def _estimate(text, proj):
    """Fit likely proportional / fixed advances, then prefer the nearest ink-free cuts."""
    n = len(text)
    size = len(proj)
    blanks = proj == 0
    distance = cv2.distanceTransform(blanks.astype("uint8")[None, :], cv2.DIST_L1, 3).ravel()
    best = None
    proportions = [(0, 0)]
    if any(unicodedata.east_asian_width(c) not in "WF" for c in text):
        proportions.extend([(0.5, 0.5), (1.0, 1.0)])
        if any(c.isupper() for c in text):
            proportions.extend([(1.0, 0), (1.0, 0.5), (0.5, 0)])
    for variant, latin in proportions:
        widths = _weights(text, variant, latin)
        inset = _margin(text[0], False, widths[0])
        end = _margin(text[-1], True, widths[-1])
        em = size / max(0.1, widths.sum() - inset - end)
        pred = (np.cumsum(widths)[:-1] - inset) * em
        if not pred.size:
            return np.array([0, size]), 0, em
        radius = max(2, int(min(32, em * 0.44)))
        shifts = np.arange(-radius, radius + 1)
        centers = (np.round(pred - 0.5).astype(int)[:, None] + shifts).clip(0, size - 1)
        gap = distance[centers]
        delta = np.abs(centers + 0.5 - pred[:, None]) / em
        penalty = np.maximum(0.55, np.minimum(widths[:-1], widths[1:]))
        cost = (delta / penalty[:, None]) ** 2 + np.minimum(1.0, proj[centers] / max(1.0, 0.12 * em)) * 0.5
        cost -= np.minimum(gap, em * 0.10) * (0.25 / em)
        indices = cost.argmin(axis=1)
        cuts = centers[np.arange(n - 1), indices]
        coords = np.r_[0, cuts, size]
        score = cost.min(axis=1).mean() + 0.20 * np.mean(((np.diff(coords) - np.diff(np.r_[0, pred, size])) / em) ** 2)
        if best is None or score < best[0]:
            best = (score, coords, em)
    return best[1], best[0], best[2]


def _digit_run(text, span, proj, em, left, right, stamped):
    """Recover an isolated run of uniform digits when nearby text distorts the line fit."""
    a, b = span
    token = text[a:b]
    suffix = 1 if stamped and token[-1].isalpha() and unicodedata.east_asian_width(token[-1]) in "WF" else 0
    digits = token[: len(token) - suffix]
    if not (4 <= len(digits) <= 24 and digits.isascii() and digits.isdecimal()):
        return None
    if (a and text[a - 1].isdecimal()) or (b < len(text) and text[b].isdecimal()):
        return None

    lo = np.flatnonzero((proj > 0) & np.r_[True, proj[:-1] == 0])
    hi = np.flatnonzero((proj > 0) & np.r_[proj[1:] == 0, True]) + 1
    # Full-width ideographs set the scale. A run of digits typically has
    # half that advance. Reject irregular spacing, specks and punctuation.
    n = len(digits)
    if len(lo) < n or len(lo) > 1024:
        return None
    ink_per_run = np.add.reduceat(proj, lo)
    if stamped and n >= 7 and len(lo) > n:
        keep = ink_per_run >= max(5, 0.12 * np.median(ink_per_run))
        lo, hi, ink_per_run = lo[keep], hi[keep], ink_per_run[keep]
    options = []
    for i in np.flatnonzero(np.abs(lo - left) < (2.0 if stamped else 1.2) * em):
        if i + n + suffix > len(lo):
            break
        stop = i + n
        widths = hi[i:stop] - lo[i:stop]
        centers = (lo[i:stop] + hi[i:stop]) * 0.5
        pitch = (centers[-1] - centers[0]) / (n - 1)
        if not (0.37 * em <= pitch <= 0.70 * em and widths.min() >= pitch * 0.30 and widths.max() <= pitch * 1.14):
            continue
        if np.max(np.abs(np.diff(centers) - pitch)) > 0.31 * pitch:
            continue
        masses = ink_per_run[i:stop]
        if masses.min() < 0.32 * np.median(masses):
            continue
        # A narrow mark just before a candidate may be its first digit.
        # Never slide the match past it to include a neighbouring symbol.
        if (
            i
            and hi[stop + suffix - 1] > right + 0.25 * em
            and lo[i] > left + 0.33 * em
            and lo[i - 1] >= left - 0.15 * em
            and centers[0] - (lo[i - 1] + hi[i - 1]) / 2 <= 1.36 * pitch
        ):
            continue
        if suffix and not 1.3 * pitch <= hi[stop] - lo[stop] <= 2.25 * pitch:
            continue
        end = int(hi[stop + suffix - 1])
        if abs(end - right) <= em * (1.7 if stamped else 1.1):
            loss = 0.0
            # Repeated digits should have similar widths. A tie leaves the
            # coordinates at the original line fit rather than guessing.
            for digit in sorted(set(digits)):
                indices = [k for k, c in enumerate(digits) if c == digit]
                loss += np.ptp(widths[indices]) / pitch
            options.append((loss, int(lo[i]), end))
    options.sort()
    if len(options) == 1 or (options and options[0][0] + 0.2 < options[1][0]):
        return options[0][1:]
    return None


def _refine_number(text, span, proj, em, cut_left, cut_right, stamped):
    """Correct uncertain horizontal bounds without moving a known outer edge."""
    start, end = span
    refined = _digit_run(text, span, proj, em, cut_left, cut_right, stamped)
    if stamped:
        # A bold digit may touch a neighbour through a single compressed pixel.
        # Require two consistent projections. On long numbers with a fixed
        # start we can also exclude a weak trailing punctuation mark.
        dense = _digit_run(text, span, np.where(proj > 1, proj, 0), em, cut_left, cut_right, True)
        if dense and dense != refined:
            firm = _digit_run(text, span, np.where(proj > 2, proj, 0), em, cut_left, cut_right, True)
            if (firm and max(abs(dense[j] - firm[j]) for j in (0, 1)) <= 0.12 * em) or (
                refined is None
                and len(text[start:end]) >= 8
                and abs(cut_left - dense[0]) < 0.25 * em
                and cut_right > dense[1] + em * 0.4
            ):
                refined = dense
    if refined is not None and max(abs(refined[0] - cut_left), abs(refined[1] - cut_right)) > 0.26 * em:
        # Do not contract across a marginal stroke. A large shift requires
        # evidence of an overprint corrupting the line's character count.
        lx, rx = refined
        if not stamped and lx < cut_left - 0.3 * em and rx < cut_right - 0.3 * em:
            return cut_left, cut_right
        if start and (lx <= cut_left or (stamped and lx - cut_left > 0.55 * em)):
            cut_left = lx
        if end < len(text) and (rx >= cut_right or (stamped and cut_right - rx > 0.55 * em)):
            cut_right = rx
    return cut_left, cut_right


def _isolate_line(ink, box, x0, y0, pad):
    """Cut only at whitespace beside the line. A tight OCR box can cross a stroke."""
    (left, top), (right, other), (_, bottom), (_, last) = box
    if ink.shape[1] > 24000 or right - left < 4 or min(last - top, bottom - other) < 4:
        return ink
    height, width = ink.shape
    columns = np.arange(width)
    slope = (other - top) / (right - left)
    if abs(slope) > 0.15:
        return ink
    offsets = (columns + (x0 - left)) * slope
    upper = np.rint(offsets + top - y0).astype(np.int32)
    lower = np.rint(offsets + last - y0).astype(np.int32)
    margin = max(3, min(pad, 5))
    cuts = []
    # Inspect a narrow band beside each edge. Offsets run outward.
    for edge, sign in ((upper, -1), (lower, 1)):
        choices = np.arange(-2, margin + 1, dtype=np.int32)
        indices = edge[None, :] + sign * choices[:, None]
        outside = (indices < 0) | (indices >= height)
        values = ink[indices.clip(0, height - 1), columns] & ~outside
        gaps = ~values.any(axis=1)
        free = np.flatnonzero(gaps & np.r_[gaps[1:], False])
        cut = int(choices[free[0]]) if len(free) else margin
        if not len(free):
            # Closely set text can leave only one clear scan line. A true
            # trough is followed by a second band of substantial ink.
            mass = values.sum(axis=1)
            idx = int(mass.argmin())
            if (
                0 < idx < len(mass) - 1
                and mass[idx] <= width * 0.01
                and mass[idx + 1 :].max() >= max(6, width * 0.035, mass[idx] * 5)
            ):
                cut = int(choices[idx])
        cuts.append(edge + sign * cut)
    y = np.arange(height, dtype=np.int32)[:, None]
    return ink & (y >= cuts[0]) & (y <= cuts[1])


def _locate(box, text, span, image):
    start, end = span
    xs, ys = zip(*box)
    left, top, right, bottom = min(xs), min(ys), max(xs), max(ys)
    height = bottom - top
    if height < 5 or right - left < height * 0.32 or abs(ys[0] - ys[1]) > max(0.45 * height, (right - left) * 0.10):
        return None
    pad = max(2, min(8, int(height * 0.12)))
    x0 = max(0, math.floor(left) - pad)
    y0 = max(0, math.floor(top) - pad)
    x1 = min(image.shape[1], math.ceil(right) + pad)
    y1 = min(image.shape[0], math.ceil(bottom) + pad)
    band = isinstance(box, MeasuredBox)
    if band:
        y0, y1 = max(0, int(top) - 1), min(image.shape[0], int(bottom) + 1)
        # At low resolution the first few antialiased strokes may be lighter
        # than the projection threshold. Include them before fitting the cuts.
        extra = 3 if height <= 15 else 1
        x0, x1 = max(0, math.floor(left) - extra), min(image.shape[1], math.ceil(right) + extra)
    roi = image[y0:y1, x0:x1]
    if roi.size == 0 or (x1 - x0) * (y1 - y0) > 3_000_000:
        return None
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY) if roi.ndim == 3 else roi
    if gray.max() - int(gray.min()) < 30:
        return None
    ink = gray < (205 if band and height <= 15 else 160)
    stamped = False
    if roi.ndim == 3 and roi.shape[2] == 3:
        # Suppress an overprinted warm stroke only for measuring glyph positions.
        # Ordinary red lettering within a line must still count as text.
        colored = (roi[:, :, 2] >= 180) & (gray < 160)
        count = int(colored.sum())
        crosses = colored[:2].sum() >= 4 or colored[-2:].sum() >= 4
        if crosses and 0.02 * ink.sum() < count < 0.8 * ink.sum():
            stamped = True
            # Keep a separately printed red word if it would leave a long empty interval.
            dark = ink & ~colored
            occupied = np.flatnonzero(dark.any(axis=0))
            gaps = np.diff(np.r_[-1, occupied, dark.shape[1]])
            if gaps.max() < 1.1 * height:
                ink = dark
    slope = abs(ys[1] - ys[0]) > height * 0.10
    if not band and not stamped and (slope or ink[0].any() or ink[-1].any()):
        ink = _isolate_line(ink, box, x0, y0, pad)
    if ink.mean() > 0.59:
        return None
    # Bound temporary memory by row and column count, not by the number of dark pixels.
    yy = np.flatnonzero(ink.any(axis=1))
    if not len(yy):
        return None
    columns = ink.sum(axis=0)
    xx = np.flatnonzero(columns)
    begin = int(xx[0])
    stop = int(xx[-1]) + 1
    proj = columns[begin:stop]
    # A neighboring Latin word sometimes extends a few pixels into a separate
    # number box. Drop its fragment only when every digit is still accounted for.
    if text.isascii() and text.isdecimal() and len(text) >= 4:
        starts = np.flatnonzero((proj > 0) & np.r_[True, proj[:-1] == 0])
        ends = np.flatnonzero((proj > 0) & np.r_[proj[1:] == 0, True]) + 1
        if len(starts) == len(text) + 1 and ends[0] <= pad * 2 and starts[1] - ends[0] >= max(2, pad) and begin <= 1:
            begin += int(starts[1])
            proj = proj[starts[1] :]
    boundaries, score, em = _estimate(text, proj)
    # Coincident cuts between tightly set interior glyphs do not invalidate
    # the two outside cuts of a whole phrase. Ask for a visual check.
    ambiguous = bool(np.any(np.diff(boundaries) <= 0))
    cut_left, cut_right = int(boundaries[start]), int(boundaries[end])
    if cut_right - cut_left < 2:
        return None
    uncertain = bool(
        stamped
        or ambiguous
        or score > 0.035
        or abs(ys[0] - ys[1]) > 0.12 * height
        or (start > 0 and proj[cut_left] > 0)
        or (end < len(text) and proj[cut_right] > 0)
        or gray.max() < 185
        or "□" in text
    )
    # Dense print may have imperfect internal spacing. Retain usable
    # outer cuts with a review flag. Reject a badly fitted line.
    if score > 0.36 or em > 2.8 * height:
        return None
    if uncertain and text[start].isdecimal():
        cut_left, cut_right = _refine_number(text, span, proj, em, cut_left, cut_right, stamped)
        if end - start >= 6 and text[start:end].isascii() and text[start:end].isdecimal():
            # A digit touching its neighbour can leave a spuriously thin end cell.
            # Here the local pitch may only enlarge the protection.
            steps = np.diff(boundaries[start : end + 1])
            typical = np.median(steps)
            if 0.35 * em <= typical <= 0.74 * em:
                if steps[0] < 0.5 * typical:
                    cut_left = min(cut_left, max(0, round(boundaries[start + 1] - typical)))
                if steps[-1] < 0.5 * typical:
                    cut_right = max(cut_right, min(len(proj), round(boundaries[end - 1] + typical)))
        if cut_right - cut_left < 2:
            return None
    ax = x0 + begin
    ay = y0
    # X cuts pass between adjacent glyphs. Each cut includes part of available whitespace.
    cut_left -= 1 if start == 0 else 0
    cut_right += 1 if end == len(text) else (1 if cut_right < len(proj) and proj[cut_right] > 0 else 0)
    if (
        uncertain
        and text[end - 1].isdecimal()
        and end < len(text)
        and cut_right < len(proj)
        and proj[cut_right - 1] > 0
    ):
        cut_right += 1
    if slope:
        local = ink[:, max(0, begin + cut_left) : begin + cut_right]
        ys_local = np.flatnonzero(local.any(axis=1))
        if len(ys_local) and ys_local[-1] - ys_local[0] > em * 0.4:
            yy = ys_local
    if stamped:
        # Measure height at the selected glyphs. Ignore a few isolated dots of overprint.
        masses = ink[:, max(0, begin + cut_left) : begin + cut_right].sum(axis=1)
        active = np.flatnonzero(masses >= max(2, masses.max() * 0.075))
        if len(active) and active[-1] - active[0] > em * 0.45:
            inset = max(3, math.ceil(em * 0.24))
            yy = np.array([max(yy.min(), active[0] - inset), min(yy.max(), active[-1] + inset)])
    # Low-resolution cuts index a whitespace pixel. Start at its centre, not
    # at the preceding glyph's edge when projected onto the original bitmap.
    x_start = int(ax + cut_left)
    if band and height <= 15 and start and 0 <= cut_left < len(proj) and not proj[cut_left]:
        x_start += 0.5
    bounds = (
        max(0, x_start),
        max(y0 if band else 0, int(ay + yy.min() - 1)),
        min(image.shape[1], int(ax + cut_right)),
        min(y1 if band else image.shape[0], int(ay + yy.max() + 2)),
    )
    if not stamped and not band and not ambiguous:
        refined = glyph_bounds(image, bounds, text[start:end], protect_tips=True)
        if refined is not None:
            return refined, uncertain
    return bounds, uncertain


def ink_sub_rect(box, text, span, image, scale):
    """Return ((x, y, width, height), review_needed) in clip-local PDF points."""
    try:
        if (
            image is None
            or not text
            or len(text) > 512
            or not 0 <= span[0] < span[1] <= len(text)
            or not math.isfinite(scale)
            or scale <= 0
            or len(box) != 4
        ):
            return None
        result = _locate(box, text, span, image)
        if result is None:
            return None
        (x0, y0, x1, y1), review = result
        return (x0 / scale, y0 / scale, (x1 - x0) / scale, (y1 - y0) / scale), review
    except (TypeError, AttributeError, RuntimeError, ValueError, IndexError, OverflowError, cv2.error):
        return None
