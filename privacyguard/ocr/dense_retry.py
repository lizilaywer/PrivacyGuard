# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Bounded second reading for fragmented, closely set lines in a single scan."""

import cv2
import fitz
import numpy as np
from PyQt6.QtCore import QRectF

from privacyguard.utils.literal_keywords import KEYWORD_RULE, keyword_components
from .glyph_bounds import is_han_run
from .ink_alignment import ink_sub_rect
from .line_wrap import WrapMatcher, image_dividers
from .scan_lines import _box, _compatible


def _angle(gray, stopped):
    """Use horizontal ink density to verify one rotation across the page."""
    h, w = gray.shape
    # Subsample columns only. Keep the narrow gaps between printed rows.
    step = max(1, w//480)
    pixels = (gray[:, ::step] < 155).astype(np.uint8)

    def score(angle):
        if stopped():
            raise InterruptedError()
        transform = cv2.getRotationMatrix2D((w/2, h/2), angle, 1)
        transform[0, 1:] /= step
        transform[1, 0] *= step
        mask = cv2.warpAffine(pixels, transform, (pixels.shape[1], h), flags=cv2.INTER_NEAREST)
        rows = mask.sum(axis=1, dtype=np.int32).clip(0, pixels.shape[1]*.3)
        return np.linalg.norm(np.diff(rows))

    baseline = score(0)
    coarse = max(np.arange(-3, 3.1, .25), key=score)
    if abs(coarse) < .25 or score(coarse) < baseline*1.13:
        return 0.
    return float(max(np.arange(coarse-.15, coarse+.16, .05), key=score))


def _rows(image):
    height, width = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    ink = (gray < 155).astype(np.uint8)
    bars = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((max(37, height//30), 1), np.uint8))
    # Ignore the fringe of a form border only when locating line ends.
    # A bar *inside* a line continues to veto that line.
    ink[cv2.dilate(bars, np.ones((3, 7), np.uint8)) > 0] = 0
    active = ink.sum(axis=1) >= 6
    starts = np.flatnonzero(active & np.r_[True, ~active[:-1]])
    stops = np.flatnonzero(active & np.r_[~active[1:], True]) + 1
    if len(starts) > 256:
        return []
    possible = []
    for y, v in zip(starts.tolist(), stops.tolist()):
        h = v-y
        if not 11 <= h <= 72:
            continue
        xs = np.flatnonzero(ink[y:v].any(axis=0))
        pieces = np.split(xs, np.flatnonzero(np.diff(xs) > 1.45*h)+1)
        groups = [p for p in pieces if len(p) and p[-1]-p[0] > 6*h]
        if len(groups) != 1:
            continue
        x, u = int(groups[0][0]), int(groups[0][-1])+1
        if (bars[y:v, x:u].any() or not .025 < ink[y:v, x:u].mean() < .5
                or u-x > min(1800, h*60)):
            continue
        possible.append((x, y, u, v))
    result = []
    for idx, row in enumerate(possible):
        x, y, _, v = row
        for a, b, _, d in possible[max(0, idx-1):idx] + possible[idx+1:idx+2]:
            if (abs(a-x) < 2*(v-y) and .8 <= (d-b)/(v-y) <= 1.25
                    and abs(b+d-y-v) < 3*(v-y)):
                result.append(row)
                break
    return result


def _read(image, rows, engine, stopped):
    lines = []
    for pos in range(0, len(rows), 6):
        if stopped():
            raise InterruptedError()
        batch = rows[pos:pos+6]
        crops = [cv2.copyMakeBorder(image[y:v, x:u], 2, 2, 2, 2, cv2.BORDER_CONSTANT,
                                    value=(255, 255, 255)) for x, y, u, v in batch]
        results = engine.recognize_lines(crops)
        if len(results) != len(batch):
            return []
        for (text, score), row in zip(results, batch):
            # Keep missing and uncertain readings as physical barriers.
            if not (.96 <= score <= 1 and _compatible(text, row)) or "□" in text or "�" in text:
                text = ""
            lines.append((_box(row), text, []))
    return lines


def _map(bounds, inverse, clip, scale):
    x, y, w, h = bounds
    corners = np.array(((x, y, 1.), (x+w, y, 1.), (x, y+h, 1.), (x+w, y+h, 1.)))
    points = (corners @ inverse.T)/scale + np.array(clip[:2])
    return fitz.Rect(*points.min(axis=0), *points.max(axis=0)) & fitz.Rect(clip)


def _agrees(records, row, text, start, end, matrix, length=6):
    """Require context at this physical row before correcting a primary box."""
    x, y, u, v = row
    if len(text) < length or end-start > length or text.count(text[start:end]) != 1:
        return False
    for box, raw, _ in records:
        if len(box) != 4 or len(raw) < length or text[start:end] not in raw:
            continue
        cx, cy = np.mean(box, axis=0)
        a, b = matrix @ (cx, cy, 1)
        if not (x < a < u and y <= b <= v):
            continue
        for i in range(max(0, end-length), min(start, len(text)-length)+1):
            if text[i:i+length] in raw:
                return True
    return False


def _outer_ink(flat, row, bounds, leading, trailing):
    """The projection threshold can lose faint strokes on an exposed edge."""
    x, y, u, v = row
    a, b, w, h = bounds
    c, d = a+w, b+h
    ry = max(2, round(.18*(v-y)))
    pad = ry if leading else 0
    after = ry if trailing else 0
    x0, x1 = max(0, int(a)-pad), min(flat.shape[1], int(c)+after)
    y0, y1 = max(0, int(b)-ry), min(flat.shape[0], int(d)+ry)
    gray = cv2.cvtColor(flat[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    ink = gray < 210
    if leading:
        while a > x0 and ink[int(b)-y0:int(d)-y0, int(a)-x0-1].any():
            a -= 1
    if trailing:
        while c < x1 and ink[int(b)-y0:int(d)-y0, int(c)-x0].any():
            c += 1
    band = ink[:, int(a)-x0:int(c)-x0]
    while b > y0 and (band[int(b)-y0-1] & band[int(b)-y0]).any():
        b -= 1
    while d < y1 and (band[int(d)-y0] & band[int(d)-y0-1]).any():
        d += 1
    # At an exposed line end half a device pixel may be lost when the
    # rectified corner is projected onto a different export grid.
    if leading and a >= x0+2 and not ink[:, int(a)-x0-2:int(a)-x0].any():
        a -= .5
    if trailing and c+2 <= x1 and not ink[:, int(c)-x0:int(c)-x0+2].any():
        c += .5
    return a, b, c-a, d-b


def retry(image, records, clip, scale, patterns, engine, stopped, *, corroborated=None):
    """Return extra literal readings only. Do not change any regular-expression results."""
    h, w = image.shape[:2]
    if (not 12 <= len(records) <= 256 or min(h, w) < 500 or h*w > 3_000_000
            or not callable(getattr(engine, "recognize_lines", None)) or stopped()):
        return [], []
    terms = [(t, p) for t, p in patterns if 2 <= len(t) <= 8 and is_han_run(t)]
    if not terms or sum(len(r[1]) >= 5 for r in records) < 5:
        return [], []
    angle = _angle(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), stopped)
    matrix = cv2.getRotationMatrix2D((w/2, h/2), angle, 1)
    flat = cv2.warpAffine(image, matrix, (w, h), borderValue=(255,)*3) if angle else image
    rows = _rows(flat)
    if not 8 <= len(rows) <= 42 or sum((u-x)*(v-y) for x, y, u, v in rows) > 800_000:
        return [], []
    if not angle:
        # No second reading of a full set of already separated lines.
        measured = [sum(p[1] for p in box)/4 for box, text, _ in records
                    if len(box) == 4 and len(text) >= 6]
        if sum(not any(y <= cy <= v for cy in measured) for _, y, _, v in rows) < 2:
            return [], []
    lines = _read(flat, rows, engine, stopped)
    if stopped():
        raise InterruptedError()
    if sum(bool(t) for _, t, _ in lines) < 6:
        return [], []
    inverse = cv2.invertAffineTransform(matrix)

    def locate_index(i, start, end):
        box, text, _ = lines[i]
        result = ink_sub_rect(box, text, (start, end), flat, 1)
        if result is None:
            return None
        bounds, _ = result
        x, y, u, v = rows[i]
        if not .62 <= bounds[2]/((v-y)*(end-start)) <= 1.6:
            return None
        if start == 0 or end == len(text):
            bounds = _outer_ink(flat, rows[i], bounds, start == 0, end == len(text))
        return _map(bounds, inverse, clip, scale)

    def blocked(a, b):
        if b.index != a.index+1:
            return True
        x, y, u, v = rows[a.index]
        left, top, right, bottom = rows[b.index]
        if not 0 < top-v <= .55*(v-y):
            return True
        # Crossing table rules or an unrecognised intervening row is unsafe.
        margin = min(v-y, bottom-top)
        strip = flat[y:bottom, min(x, left):max(u, right)]
        ink = (cv2.cvtColor(strip, cv2.COLOR_BGR2GRAY) < 170).astype(np.uint8)
        for length, dilation in (((1, max(20, 3*margin)), (3, 1)),
                                 ((round(1.35*margin), 1), (1, 3))):
            solid = cv2.morphologyEx(cv2.dilate(ink, np.ones(dilation, np.uint8)),
                                    cv2.MORPH_OPEN, np.ones(length, np.uint8),
                                    borderType=cv2.BORDER_CONSTANT, borderValue=0)
            if solid[v-y-1:top-y+1].any():
                return True
        return False

    singles = []
    for i, (_, text, _) in enumerate(lines):
        if stopped():
            raise InterruptedError()
        for start, end, keys in keyword_components(text, terms):
            if len(singles) >= 96:
                return [], []
            area = locate_index(i, start, end)
            if area is not None and not area.is_empty:
                rect = QRectF(area.x0, area.y0, area.width, area.height)
                singles.append((rect, tuple(keys), KEYWORD_RULE))
                if corroborated is not None and _agrees(records, rows[i], text, start, end, matrix):
                    corroborated.add(rect.getRect())
                    if _agrees(records, rows[i], text, start, end, matrix, length=10):
                        corroborated.add(("context", rect.getRect()))
    pairs = WrapMatcher(terms).image(
        lines, clip, scale, lambda r, a, b: locate_index(r.index, a, b), blocked=blocked,
        dividers=image_dividers(flat, clip, scale))
    return singles, pairs


def reconcile(primary, additions, uncertain, corroborated=()):
    """Keep a matching primary location unless it clearly spans more than one line."""
    if len(primary)+len(additions) > 512:
        return primary
    output = list(primary)
    # One oversized primary may cover two occurrences. Never reassign it
    # to just one of them or transfer its label to the wrong occurrence.
    def unique_match(box, term):
        return sum(1 for other, keys, _ in additions if term == keys
                   and box.intersected(other).width() > .4*other.width()
                   and box.intersected(other).height() > .45*other.height()) == 1

    for new in additions:
        rect, term, _ = new
        overlaps = []
        for i, (box, keys, rule) in enumerate(output):
            if rule != KEYWORD_RULE or keys != term:
                continue
            shared = box.intersected(rect)
            if (shared.height() > .45*min(box.height(), rect.height())
                    and shared.width() > .4*min(box.width(), rect.width())):
                overlaps.append(i)
        if not overlaps:
            output.append(new)
            uncertain.add(rect.getRect())
        elif len(overlaps) == 1:
            idx = overlaps[0]
            old = output[idx][0]
            intersection = old.intersected(rect)
            # A detection spanning two lines can drift a full glyph sideways.
            # Require ten consecutive identical characters on this line and
            # comparable widths before trusting the tighter measurement.
            wide_context = (("context", rect.getRect()) in corroborated
                            and old.height() >= 2*rect.height()
                            and .85 <= old.width()/rect.width() <= 1.15)
            if (rect.getRect() in corroborated and old.getRect() in uncertain
                    and old.height() > 1.45*rect.height() and intersection.height() >= .85*rect.height()
                    and (wide_context or intersection.width() >= .54*max(old.width(), rect.width()))
                    and unique_match(old, term)):
                output[idx] = new
                uncertain.add(rect.getRect())
    return output
