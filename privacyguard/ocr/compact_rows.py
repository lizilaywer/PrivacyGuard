# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""In-memory layout evidence for tightly spaced scanned Chinese print."""

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class LineBox:
    index: int
    left: int
    top: int
    right: int
    bottom: int
    em: float
    confidence: float
    measured: bool
    short: bool

    @property
    def centre(self):
        return (self.top + self.bottom) * .5


class RowBands(dict):
    """Ordinary ink bands plus strictly paired alternatives. Never cache pixels."""

    def __init__(self):
        super().__init__()
        self.paired = {}
        self.rulings = []


def _vertical_rule(crop, ink, left, top, upper, lower, middle):
    """A continuous rule cuts through the leading between two text rows.

    A rule can sit exactly one character from the left margin. In the
    gutters beside the end glyphs, require a run longer than a full glyph.
    """
    em = upper.em
    start = max(0, round(lower.left + .75*em) - left)
    end = round(upper.right - .75*em) - left
    y0 = round(middle - .10*em) - top
    y1 = round(middle + .06*em) - top
    if start >= end or not 0 <= y0 < y1 <= ink.shape[0]:
        return None
    strip = ink[:, start:end]
    possible = np.flatnonzero(strip[y0:y1].all(axis=0))
    if not len(possible):
        return None
    # Don't treat a red seal, a signature or an isolated dark dot as a line.
    # Only inspect columns already dark through the middle of the gap.
    if crop.ndim == 3:
        colors = crop[:, possible + start, :3]
        strip = (colors.max(axis=2) < 160) & (np.ptp(colors, axis=2) <= 36)
    else:
        strip = strip[:, possible]
    xs = left + start + possible
    interior = (xs >= round(lower.left + 1.25*em)) & (xs < round(upper.right - .9*em))
    for columns, length in ((interior, .96), (~interior, 1.32)):
        if not columns.any():
            continue
        kernel = np.ones((round(length*em) | 1, 1), np.uint8)
        bars = cv2.morphologyEx(strip[:, columns].astype(np.uint8), cv2.MORPH_OPEN, kernel,
                                borderType=cv2.BORDER_CONSTANT, borderValue=0)
        hits = np.flatnonzero(bars[y0:y1].all(axis=0))
        if len(hits):
            return int(xs[columns][hits[0]])
    return None


def _short_pair(ink, left, top, upper, lower, middle):
    """Require a true full-width gap, then trim the next row at its own edge."""
    em = upper.em
    y0 = round(middle - .27*em) - top
    y1 = round(middle + .27*em) - top
    if y0 < 0 or y1 > len(ink) or ink[y0:y1].any(axis=1).all():
        return None
    lead = ink[:, lower.left-left:lower.right-left].any(axis=1)
    spaces = np.flatnonzero(~lead[y0:y1]) + y0
    cut = int(spaces[np.argmin(np.abs(spaces + top - middle))])
    # Don't split disconnected internal strokes at the top of a single glyph.
    limit = round(lower.centre + .35*em) - top
    bottom = lower.bottom - top
    blanks = np.flatnonzero(~lead[limit:bottom+2])
    stop = limit + int(blanks[0]) if len(blanks) else bottom
    occupied = np.flatnonzero(lead[cut+1:stop])
    if not len(occupied):
        return None
    first = top + cut + 1 + int(occupied[0])
    last = top + cut + 2 + int(occupied[-1])
    end = min(upper.bottom, cut + top)
    if .73*em <= last-first <= 1.18*em and .73*em <= end-upper.top <= 1.18*em:
        return (upper.top, end), (first, last)
    return None


def _isolated_end(ink, left, top, upper, lower, middle, before, after):
    """Allow a short last glyph with a local gap in otherwise solid leading.

    Require matching paragraph pitch on BOTH sides, quiet gutters at the
    first character, and a clear interval beside the isolated last glyph.
    """
    em = upper.em
    if (before is None or after is None or upper.measured or not 18 <= em <= 80
            or upper.right-upper.left < 9*em or lower.right-lower.left > 1.65*em
            or abs(lower.left-upper.left) > .35*em
            or not .90 <= (lower.centre-upper.centre)/em <= 1.12):
        return None
    for row, distance in ((before, upper.centre-before.centre), (after, after.centre-lower.centre)):
        if (row.confidence < .95 or abs(row.left-upper.left) > .4*em or
                not .85*em <= row.em <= 1.15*em or row.right-row.left < 7*em or
                not .84*em <= distance <= 1.16*em):
            return None
    # A single blank at the left can be genuine even if lower strokes
    # elsewhere on the preceding line extend one row farther down.
    x = max(0, lower.left-left)
    ledge = lower.right-left
    lead = ink[:, x:ledge].any(axis=1)
    slots = []
    for centre in (middle-em, middle, middle+em):
        empty = np.flatnonzero(~lead & (np.abs(np.arange(len(lead))+top-centre) <= .14*em))
        if not len(empty):
            return None
        slots.append(int(empty[np.argmin(np.abs(empty+top-centre))]))
    first, cut, end = slots
    if not all(.85*em <= h <= 1.13*em for h in (cut-first, end-cut)):
        return None
    # A tip at the upper baseline can extend by one pixel into the empty
    # interval. Never tolerate a continuous mark through the short row.
    if (ink[cut+1, ledge:].sum() > 1 or ink[cut].mean() > .1 or
            ink[cut+2:end-round(.12*em), ledge:].any()):
        return None
    tail = ink[first+1:cut+1, -round(2*em):].any(axis=1)
    active = np.flatnonzero(lead[cut+1:end])
    if len(active) < .7*em or tail.sum() < .7*em or active[-1]-active[0] < .67*em:
        return None
    return (top+first+1, top+cut+1), (top+cut+1+int(active[0]), top+cut+2+int(active[-1]))


def measure_pairs(image, boxes, bands):
    """One bounded pass per image. Existing matches retain their original boxes."""
    ordered = sorted(boxes, key=lambda box: box.centre)
    budget = 3_000_000
    for i, upper in enumerate(ordered):
        em = upper.em
        if not 8 < em < 120 or upper.right-upper.left < 5*em:
            continue
        for lower in ordered[i+1:i+9]:
            pitch = (lower.centre-upper.centre)/em
            if pitch > 1.65:
                break
            if pitch < .8 or not -.6*em <= upper.left-lower.left <= 2.45*em:
                continue
            middle = (upper.centre + lower.centre)*.5
            left = max(0, min(upper.left, lower.left) - 2)
            right = min(image.shape[1], upper.right + 2)
            top = max(0, round(middle - 1.2*em))
            bottom = min(image.shape[0], max(lower.bottom + 2, round(middle + .45*em)))
            if left >= right or top >= bottom:
                continue
            budget -= (right-left)*(bottom-top)
            if budget < 0:
                return
            crop = image[top:bottom, left:right]
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
            ink = gray < 160
            x = _vertical_rule(crop, ink, left, top, upper, lower, middle)
            if x is not None:
                bands.rulings.append((middle, x))
                continue
            if (not lower.short or min(upper.confidence, lower.confidence) < .95
                    or lower.right > right or upper.index in bands.paired or lower.index in bands.paired):
                continue
            split = None
            if upper.measured:
                split = _short_pair(ink, left, top, upper, lower, middle)
            elif i and i+2 < len(ordered) and lower is ordered[i+1]:
                split = _isolated_end(ink, left, top, upper, lower, middle,
                                      ordered[i-1], ordered[i+2])
            if split:
                bands.paired[upper.index] = (*split[0], upper.index)
                bands.paired[lower.index] = (*split[1], upper.index)
