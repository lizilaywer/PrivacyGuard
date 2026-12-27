# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Check the layout of split printed keywords against an unprocessed view.

The user-selected OCR result remains authoritative. Only corroborate existing
text on the same physical lines. Never use this to invent a new single-line
match or to join two blocks. The second view carries no adjustments.
"""
import numpy as np
from PyQt6.QtCore import QRectF

from privacyguard.utils.literal_keywords import keyword_components, KEYWORD_RULE
from .glyph_bounds import is_han_run
from .ink_alignment import ink_sub_rect
from .line_wrap import WrapMatcher, retain_original_wraps
from .scan_lines import row_bands, recover_rows
from .scan_orientation import reading_groups

SCALE = 1.5


def _geometry(row, scale):
    xs, ys = zip(*row.box)
    return min(xs)/scale, (min(ys)+max(ys))/(2*scale), max(xs)/scale, (max(ys)-min(ys))/scale


def _repair_leading(records, scale):
    """Recognize a single boxed initial only if it overlaps its own printed row."""
    from dataclasses import replace
    ordered = sorted(records, key=lambda r: _geometry(r, scale)[1])
    result = []
    for r in ordered:
        if result:
            last = result[-1]
            a, b = (r, last) if len(r.text) == 1 else (last, r)
            if len(a.text) == 1 and is_han_run(a.text) and len(b.text) >= 6:
                x, y, u, h = _geometry(a, scale)
                bx, by, bu, bh = _geometry(b, scale)
                pitch = (bu-bx) / len(b.text)
                if (abs(y-by) <= .25*min(h, bh) and .48*pitch <= bx-x <= 1.3*pitch
                        and bx <= u < bx+.8*pitch):
                    box = ((x*scale, (by-bh/2)*scale), (bu*scale, (by-bh/2)*scale),
                           (bu*scale, (by+bh/2)*scale), (x*scale, (by+bh/2)*scale))
                    result[-1] = replace(b, text=a.text+b.text, box=box, confidence=min(a.confidence, b.confidence))
                    continue
        result.append(r)
    return result


def _seams(rows, keywords, scale):
    """Exact text on adjacent, aligned lines only. No approximate substitutions."""
    if not 4 <= len(rows) <= 64 or not 1 <= len(keywords) <= 128:
        return []
    ordered = sorted(rows, key=lambda r: _geometry(r, scale)[1])
    if sum(len(r.text) >= 6 and r.confidence >= .9 for r in rows) < 3:
        return []
    boxes = [_geometry(r, scale) for r in ordered if len(r.text) >= 6 and r.confidence >= .9]
    seams = []
    for a, b in zip(ordered, ordered[1:]):
        left, right = a.text.rstrip(), b.text.lstrip()
        if min(a.confidence, b.confidence) < .9 or not 6 <= len(left) <= 100 or not 1 <= len(right) <= 100:
            continue
        x, y, u, h = _geometry(a, scale)
        bx, by, _, _ = _geometry(b, scale)
        pitch = (u-x)/len(left)
        if not (4 <= pitch <= 64 and .7*pitch <= h <= 2.2*pitch
                and abs(x-bx) <= .65*pitch and .85*pitch <= by-y <= 2.05*pitch):
            continue
        # Reserve the extra work for uneven right margins. Uniform paragraphs
        # already have strong layout evidence at the chosen resolution.
        if not any(abs(rx-bx) <= .8*pitch and abs(ry-y) < 6*pitch and ru-u >= 1.35*pitch
                   for rx, ry, ru, _ in boxes):
            continue
        for i, j, keys in keyword_components(left+right, keywords):
            if i < len(left) < j and len(keys) == 1 and is_han_run(keys[0]):
                seams.append((a, b))
    return seams


def _agrees(row, primary, scale):
    x, y, u, h = _geometry(row, SCALE)
    for first in primary:
        if first.text.strip() != row.text.strip() or min(first.confidence, row.confidence) < .9:
            continue
        a, b, c, d = _geometry(first, scale)
        if max(abs(a-x), abs(c-u)) < .6*min(d, h) and abs(y-b) < .4*min(d, h):
            return True
    return False


def compare(rows, keywords, scale, frame, budget, render, engine, stopped, owner,
            recheck, hits, pairs, review, dividers=()):
    """One bounded comparison only when a printed keyword actually straddles two rows."""
    if frame.uncertain or len(hits) > 128 or len(pairs) > 64 or budget.blocks < 1 or stopped():
        return hits, pairs
    seams = _seams(rows, keywords, scale)
    x, y, u, v = frame.clip
    if not seams or len(seams) > 6 or (SCALE*(u-x)+2)*(SCALE*(v-y)+2) > min(1_500_000, budget.pixels):
        return hits, pairs
    image, origin = render()
    if tuple(origin) != tuple(frame.clip) or not budget.take(image) or stopped():
        return hits, pairs
    raw = np.ascontiguousarray(frame.image(image))
    records = [r for r in engine.recognize(raw) if r.text.strip() and r.confidence >= .5]
    if stopped():
        raise InterruptedError()
    if not 2 <= len(records) <= 64:
        return hits, pairs
    groups = reading_groups(records, frame.upright)
    if len(groups) != 1 or groups[0][0].turn or groups[0][0].uncertain:
        return hits, pairs
    records = recover_rows(raw, records, engine, stopped, patterns=keywords)
    if not 2 <= len(records) <= 64:
        return hits, pairs
    bands = row_bands(raw, records)
    lines = [(r.box, r.text, ()) for r in records]
    clip = frame.upright

    def measure():
        import fitz
        from .line_wrap import image_dividers

        def locate(row, start, end):
            box, text, _ = lines[row.index]
            if start == 0 and end == len(text):
                area = row.rect
            else:
                found = ink_sub_rect(row.ink_box or box, text, (start, end), raw, SCALE)
                if not found:
                    return None
                a, b, w, h = found[0]
                area = fitz.Rect(a+clip[0], b+clip[1], a+w+clip[0], b+h+clip[1])
            native = recheck(frame.to_page(area), text[start:end], turn=frame.turn)
            if native is not None:
                area = fitz.Rect(frame.to_reading(native))
            return area & fitz.Rect(clip)

        def blocked(a, b):
            return not any(_agrees(records[a.index], [first], scale) and
                           _agrees(records[b.index], [second], scale) for first, second in seams)

        # Keep dividers from both resolutions, even if resampling hid a thin rule.
        barriers = tuple(dividers) + image_dividers(raw, clip, SCALE, bands=bands)
        measured = WrapMatcher(keywords).image(lines, clip, SCALE, locate, blocked=blocked,
                                              dividers=barriers, bands=bands)
        measured = [p for p in measured if len(p.terms) == 1]
        return retain_original_wraps(frame.candidates(measured), pairs) if measured else pairs

    confirmed = owner.call(measure)
    if confirmed is pairs or stopped():
        return hits, pairs
    output = list(hits)
    pending = {}
    flags = set()
    for r in records:
        if len(r.text) < 6 or not _agrees(r, rows, scale):
            continue
        for start, end, terms in keyword_components(r.text, keywords):
            if len(terms) != 1 or not is_han_run(terms[0]) or r.text.count(terms[0]) != 1:
                continue
            aligned = ink_sub_rect(r.box, r.text, (start, end), raw, SCALE)
            if not aligned:
                continue
            box = QRectF(*aligned[0]).translated(*clip[:2])
            matches = []
            for idx, (area, keys, rule) in enumerate(hits):
                if rule != KEYWORD_RULE or tuple(terms) != keys:
                    continue
                both = area.intersected(box)
                if (both.width() >= .8*max(box.width(), area.width())
                        and both.height() >= .64*max(box.height(), area.height())):
                    matches.append(idx)
            if len(matches) == 1:
                idx = matches[0]
                if aligned[1] or hits[idx][0].getRect() in review:
                    flags.add(box.getRect())
                pending[idx] = None if idx in pending else (box, tuple(terms), KEYWORD_RULE)
    for idx, correction in pending.items():
        if correction:
            output[idx] = correction
            if correction[0].getRect() in flags:
                review.add(correction[0].getRect())
    return output, confirmed
