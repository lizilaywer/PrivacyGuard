# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Search-side adapter for the same two-part candidates used by PDF scanning."""
from collections import defaultdict
import unicodedata

import fitz

from .line_wrap import Row, distinct_candidates, retain_original_wraps


def as_bounds(area):
    return (area.x0, area.y0, area.width, area.height)


def _fractions(text, start, end):
    weights = [1 if unicodedata.east_asian_width(c) in "WF" else .55 for c in text]
    total = sum(weights) or 1
    return sum(weights[:start])/total, sum(weights[:end])/total


def line_part(row, start, end):
    # Search-only approximation for the OCR cache. Do not reuse for masking.
    left, right = _fractions(row.text, start, end)
    area = row.rect
    return fitz.Rect(area.x0 + area.width*left, area.y0,
                     min(area.x1, area.x0 + area.width*right), area.y1)


def search_bounds(cached, index, value):
    """Narrow a search highlight in reading order. Preserve legacy row caches."""
    if not isinstance(cached, dict):
        return None
    regions = cached.get("regions") or ()
    for n, (start, end, rect) in enumerate(cached.get("spans", ())):
        if not start <= index < end:
            continue
        if n >= len(regions) or not rect or index+len(value) > end:
            return rect
        frame = regions[n][6] if len(regions[n]) > 6 else None
        x, y, w, h = rect
        box = (x, y, x+w, y+h)
        a, b, c, d = frame.to_reading(box) if frame else box
        left, right = _fractions(cached["text"][start:end], index-start, index-start+len(value))
        box = a+(c-a)*left, b, a+(c-a)*right, d
        x, y, u, v = frame.to_page(box) if frame else box
        return x, y, u-x, v-y
    return None


def consume_same_position(text_hits, value, bounds):
    """Consume at most one coincident text-layer hit per OCR occurrence."""
    if not bounds:
        return False
    x, y, w, h = bounds
    for i, (_, term, _, other) in enumerate(text_hits):
        if not other or value.casefold() != term.casefold():
            continue
        a, b, width, height = other
        dx = min(x+w, a+width)-max(x, a)
        dy = min(y+h, b+height)-max(y, b)
        if (dx > 0 and dy > 0 and dx*dy >= .7*min(w*h, width*height)
                and dx >= .45*max(w, width) and dy >= .45*max(h, height)):
            text_hits.pop(i)
            return True
    return False


def cached_wraps(matcher, cached):
    """Never infer that two lines with unknown image-block origins are adjacent."""
    if not matcher.active or not isinstance(cached, dict):
        return []
    regions = cached.get("regions") or []
    if not regions:
        return []
    blocks = defaultdict(list)
    originals = {}
    for (start, end, (x, y, w, h)), region in zip(cached["spans"], regions):
        if h > 0 and w > 0:
            frame = region[6] if len(region) > 6 else None
            key = (*region[:2], frame)
            rows = blocks[key]
            if len(region) > 3 and region[3]:
                originals[key] = region[3]
            band = region[2] if len(region) > 2 else ()
            bounds = x, y, x+w, y+h
            area = fitz.Rect(frame.to_reading(bounds) if frame else bounds)
            row = Row(cached["text"][start:end], area, area.height, index=len(rows))
            if band:
                row.set_band(*band)
            if len(region) > 4 and region[4]:
                top, bottom, pair = region[4]
                row.set_band(top, bottom, pair=pair)
            if len(region) > 5:
                row.skew = region[5]
            rows.append(row)
    result = []
    for (clip, dividers, frame), rows in blocks.items():
        def matches(layout):
            return list(matcher.match(layout, clip[2]-clip[0], fitz.Rect(clip), line_part,
                                      source="ocr", dividers=lambda: dividers))
        measured = matches(rows)
        prior = originals.get((clip, dividers, frame))
        if prior:
            baseline = [Row(text, fitz.Rect(x, y, x+w, y+h), h, index=i)
                        for i, (text, (x, y, w, h)) in enumerate(prior) if w > 0 and h > 0]
            measured = retain_original_wraps(measured, matches(baseline))
        result.extend(frame.candidates(measured) if frame else measured)
    return result


def wrap_results(matches):
    for item in distinct_candidates(matches):
        before, after = item.context
        yield before, item.term, after, tuple(map(as_bounds, item.parts))
