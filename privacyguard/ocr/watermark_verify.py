# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Check candidate words against the actual pixels before offering a mask."""

import math

import cv2
import numpy as np
from PyQt6.QtCore import QRectF


def _fit_edges(image, rect, term, scale, deep):
    """Locate both outer gutters together on a short line of uniform print.

    A correct OCR string alone does not certify the edges. The recognizer can
    ignore half a neighbouring character. Only try evenly spaced Han print or
    ASCII digits. Mixed / proportional text retains the existing measurement.
    """
    from .glyph_bounds import is_han_run
    digits = term.isascii() and term.isdigit()
    if not (2 <= len(term) <= 20 and (digits or is_han_run(term))):
        return rect
    x, y, right, bottom = (round(v * scale) for v in rect.getCoords())
    h = bottom-y
    units = len(term) * (.5 if digits else 1.)
    pitch = (right-x)/units
    if not (12 <= h <= 80 and .72*h <= pitch <= 1.7*h):
        return rect
    # Quick rows include extra height to accommodate skew. Only allow a
    # small movement unless a deskewed word clearly has excessive width.
    radius = round(h * (.88 if deep and pitch >= 1.17*h else .33))
    start, stop = max(0, x-radius-2), min(image.shape[1], right+radius+2)
    if not 0 <= y < bottom <= image.shape[0] or start >= stop:
        return rect
    gray = cv2.cvtColor(image[y:bottom, start:stop], cv2.COLOR_BGR2GRAY)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    strokes = cv2.divide(gray, cv2.morphologyEx(gray, cv2.MORPH_CLOSE, kernel), scale=255)
    gaps = (strokes >= 196).all(axis=0)
    beginnings = np.flatnonzero(gaps & np.r_[True, ~gaps[:-1]])
    ends = np.flatnonzero(gaps & np.r_[~gaps[1:], True])+1
    sizes = ends-beginnings
    mid = start+(ends+beginnings)//2
    mid, sizes = mid[sizes >= 2], sizes[sizes >= 2]
    lefts = np.flatnonzero(abs(mid-x) <= radius)
    rights = np.flatnonzero(abs(mid-right) <= radius)
    if not 0 < len(lefts)*len(rights) <= 80:
        return rect
    best = None
    typical = 1.116 if deep and pitch >= h else min(1.1, pitch/h)
    for i in lefts:
        for j in rights:
            left, end = int(mid[i]), int(mid[j])
            size = (end-left)/units
            if not .78*h <= size <= 1.42*h:
                continue
            step = (end-left)/len(term)
            # Prefer cuts consistent with interior spaces and pitch, without
            # letting a single wide blank margin pull the word out of place.
            interior = np.arange(1, len(term))*step+left
            distances = np.min(np.abs(mid[:, None]-interior), axis=0)
            support = np.minimum(1, distances/(step*.2)).mean()
            prior = ((size/h-typical)/.14)**2
            offset = ((left-x)/(.62*h))**2 + ((end-right)/(.62*h))**2
            gutter = min(.3, sizes[i]/h)+min(.3, sizes[j]/h)
            score = prior+offset+support*2.6-gutter*3
            if best is None or score < best[0]:
                best = score, left, end
    if best is None or best[0] > 2.8:
        return rect
    _, left, end = best
    return QRectF(left/scale, rect.y(), (end-left)/scale, rect.height())


class WordChecks:
    """Bounded local reads. Use the same engine, no second detector or file."""

    def __init__(self, deep):
        self.left = 24 if deep else 4
        self.pixels = 160_000 if deep else 36_000
        self.limited = False
        self.deep = deep

    def check(self, singles, image, scale, recognize, cancelled, *, adjusted=False, neighbors=()):
        if not singles:
            return []
        from privacyguard.utils.literal_keywords import KEYWORD_RULE
        from .scan_lines import _units
        h, w = image.shape[:2]
        accepted = {}
        wanted = {}
        # A multi-rule union need not equal any one of its member literals.
        # Never infer a different rule or replacement from a local reading.
        for index, item in enumerate(singles):
            rect, matched, rule = item
            terms = matched if rule == KEYWORD_RULE else (matched,)
            if len(terms) != 1:
                self.limited = True
                continue
            term = "".join(terms[0].split())
            if not term or len(term) > 48 or not rect.isValid():
                self.limited = True
                continue
            wanted[index] = term

        def check_batch(requests):
            if not requests:
                return
            if cancelled():
                raise InterruptedError()
            replies = recognize([p for _, _, p in requests])
            if len(replies) != len(requests):
                raise ValueError("Incomplete candidate verification")
            best = {}
            for (index, box, _), (text, score) in zip(requests, replies):
                if ("".join(text.split()) == wanted[index] and .88 <= score <= 1
                        and score > best.get(index, -1)):
                    accepted[index] = box
                    best[index] = score
            if cancelled():
                raise InterruptedError()

        # A word visible in the whole line may actually sit just left or
        # right of the measured crop. Limit correction to one character.
        for shifts in ((0,), (-.5, .5), (-1., 1.)):
            if not self.left or (shifts != (0,) and (adjusted or not self.deep)):
                break
            requests = []
            for index, term in wanted.items():
                if index in accepted or not self.left:
                    continue
                box = singles[index][0]
                unit = min(box.height(), box.width() / _units(term))
                # A line-end word may touch the first part of another wrapped
                # match. Fitting into that part would merge two labels on
                # export. A different match always owns its own space.
                adjacent = [rect for j, (rect, _, _) in enumerate(singles) if j != index]
                adjacent.extend(neighbors)

                def invades(area):
                    return any(area.intersects(other) and
                               area.intersected(other).width() > box.intersected(other).width()+1e-6
                               for other in adjacent)

                for delta in shifts:
                    if not self.left or (delta and len(term) < 2):
                        break
                    rect = box.translated(unit*delta, 0.)
                    if delta and invades(rect):
                        continue
                    if not adjusted:
                        fit = _fit_edges(image, rect, term, scale, self.deep)
                        if not invades(fit):
                            rect = fit
                    x, y, r, b = (v*scale for v in rect.getCoords())
                    x, y = math.floor(x), math.floor(y)
                    r, b = math.ceil(r), math.ceil(b)
                    size = (r-x+6)*(b-y+6)
                    if not (0 <= x < r <= w and 0 <= y < b <= h and 0 < size <= min(28000, self.pixels)):
                        continue
                    self.left -= 1
                    self.pixels -= size
                    crop = cv2.copyMakeBorder(image[y:b, x:r], 3, 3, 3, 3, cv2.BORDER_CONSTANT,
                                              value=(255,)*3)
                    requests.append((index, QRectF(rect), crop))
                if len(requests) >= 6:
                    check_batch(requests)
                    requests = []
            check_batch(requests)
        self.limited |= len(accepted) != len(singles)
        return [(accepted[i], matched, rule) for i, (_, matched, rule) in enumerate(singles) if i in accepted]
