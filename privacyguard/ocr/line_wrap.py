# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Same-column line wrapping. Candidates are inert until explicit review.

One invocation sees a single text layer or a single rendered image block. The
geometry index is sorted by baseline, not PDF object order. Full source strings
live only during the scan and are never included in the returned mask records.
"""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from math import isfinite
import re
from statistics import median
from typing import TYPE_CHECKING

import fitz

from privacyguard.utils.literal_keywords import KEYWORD_RULE, keyword_components, keyword_choice

if TYPE_CHECKING:
    from .skew_rows import SkewBand


@dataclass
class Row:
    text: str
    rect: fitz.Rect
    size: float
    cells: tuple = ()
    index: int = 0
    ink_box: tuple = ()
    refined: "Row | None" = None
    compact: "Row | None" = None
    pair: int | None = None
    skew: "SkewBand | None" = None

    def set_band(self, top, bottom, box=(), *, pair=None):
        """Attach optional layout evidence without changing the first-pass locator."""
        area = fitz.Rect(self.rect.x0, top, self.rect.x1, bottom)
        band = Row(self.text, area, area.height, index=self.index, ink_box=box, pair=pair)
        if pair is None:
            self.refined = band
        else:
            self.compact = band


@dataclass
class Candidate:
    term: str
    parts: tuple
    rule: str
    hint: str
    source: str
    context: tuple
    terms: tuple = ()
    reading_turn: int = 0

    def masks(self, labels, label=KEYWORD_RULE):
        from PyQt6.QtCore import QRectF
        from privacyguard.utils.pdf_hits import grouped_parts, token
        literal = self.rule == KEYWORD_RULE
        boxes = [QRectF(r.x0, r.y0, r.width, r.height) for r in self.parts]
        terms = self.terms or (self.term,)
        replacement, conflict = keyword_choice(terms, labels) if literal else ("", False)
        return grouped_parts(
            boxes, replacement,
            rule=label if literal else self.rule, rule_id=token(terms),
            origin=self.source, action="targeted" if label == "全文查找" else "scan",
            status="suggested", review_hint=self.hint,
            **({"reading_turn": self.reading_turn} if self.reading_turn else {}),
            conflict=conflict)


def text_rows(raw):
    for block in raw.get("blocks", ()):
        for line in block.get("lines", ()):
            if (line.get("wmode") or tuple(line.get("dir", ())) != (1, 0)
                    or not line.get("spans")):
                continue
            chars = [c for span in line["spans"] for c in span["chars"]]
            if not chars or any(len(c["c"]) != 1 for c in chars):
                continue
            size = median(s["size"] for s in line["spans"])
            if isfinite(size) and size > 0:
                yield Row("".join(c["c"] for c in chars), fitz.Rect(line["bbox"]), size,
                          tuple(fitz.Rect(c["bbox"]) for c in chars))


def ocr_rows(lines, clip, scale, bands=None):
    """Index horizontal lines returned by the same OCR pass, in display units."""
    for i, (box, text, _chars) in enumerate(lines):
        if not text or len(box) < 4:
            continue
        xs, ys = zip(*[(float(p[0])/scale+clip[0], float(p[1])/scale+clip[1]) for p in box])
        area = fitz.Rect(min(xs), min(ys), max(xs), max(ys))
        skew = getattr(bands, "skew", {}).get(i)
        if (not area.is_empty and (skew or abs(ys[1] - ys[0]) <= .35 * area.height)
                and area.width >= .38 * area.height):
            row = Row(text, area, area.height, index=i)
            if skew:
                row.skew = skew.display(scale, clip[1])
            paired = getattr(bands, "paired", {})
            if bands is not None and (i in bands or i in paired):
                from .scan_lines import _box
                x = [p[0] for p in box]
                for evidence in (bands.get(i), paired.get(i)):
                    if evidence:
                        top, bottom = evidence[:2]
                        row.set_band(top / scale + clip[1], bottom / scale + clip[1],
                                     _box((min(x), top, max(x), bottom)),
                                     pair=evidence[2] if len(evidence) > 2 else None)
            yield row


def _dividers(page):
    for path in page.get_drawings():
        for item in path["items"]:
            if item[0] == "l":
                p, q = item[1:3]
                if abs(p.y-q.y) < 1:
                    yield (p.y+q.y)/2, min(p.x, q.x), max(p.x, q.x)
            elif item[0] == "re":
                r = fitz.Rect(item[1])
                yield r.y0, r.x0, r.x1
                yield r.y1, r.x0, r.x1


def _ragged_continuation(a, b, nearby, refs, size):
    """A longer heading should not veto an otherwise aligned block of print.

    This path is for explicit OCR keywords awaiting confirmation. It never
    overrides a divider, an intervening row or an occupied right margin.
    """
    if (len(refs) < 2 or abs(a.rect.x0 - b.rect.x0) > .55 * size
            or not _HAN.fullmatch(a.text.rstrip()[-1]) or not _HAN.fullmatch(b.text.lstrip()[0])):
        return False
    right = max(refs)
    if (a.rect.width < max(7 * size, .72 * (right - b.rect.x0))
            or right - a.rect.x1 > 4 * size
            or not any(abs(edge - a.rect.x1) <= 1.35 * size for edge in refs)):
        return False
    # Do not skip a suffix or label to the right of the first line.
    middle = (a.rect.y0 + a.rect.y1) / 2
    return not any(r is not a and r is not b and r.rect.y0 <= middle <= r.rect.y1
                   and r.rect.x0 < right and r.rect.x1 > a.rect.x1 for r in nearby)


def _neighbors(rows, width, dividers, blocked, *, allow_ragged=False):
    """Use a bounded local neighborhood. Crowded overlays are ambiguous."""
    rows = sorted((r for r in rows if r.text.strip() and not r.rect.is_empty),
                  key=lambda r: r.rect.y0)
    tops = [row.rect.y0 for row in rows]
    barriers = None
    for a in rows:
        tail = a.text.rstrip()
        if not tail[-1].isalnum():
            continue
        y = a.rect.y0
        lower = bisect_left(tops, y - a.size * 6)
        upper = bisect_right(tops, y + a.size * 6)
        if upper - lower > 256:
            continue
        nearby = rows[lower:upper]
        for b in rows[bisect_left(tops, y + a.size * .68):bisect_right(tops, y + a.size*2.16)]:
            if not b.text.lstrip()[0].isalnum():
                continue
            size = min(a.size, b.size)
            if max(a.size, b.size) > 1.3*size or not .95 <= (b.rect.y0-y)/size <= 2.15:
                continue
            if not -.65 <= (a.rect.x0-b.rect.x0)/size <= 2.45:
                continue
            ya = (y + a.rect.y1)/2
            yb = (b.rect.y0 + b.rect.y1)/2
            if barriers is None:
                barriers = sorted(dividers())
                heights = [d[0] for d in barriers]
            if any(left < a.rect.x1 and right > b.rect.x0
                   for _, left, right in barriers[bisect_right(heights, ya):bisect_left(heights, yb)]):
                continue
            if blocked is not None and blocked(a, b):
                continue
            # Refuse intervening text, overlapping columns and duplicate overlays.
            if any(r is not a and r is not b and
                   y-size*.4 < r.rect.y0 < b.rect.y0+size*.4 and
                   min(r.rect.x1, a.rect.x1)-max(r.rect.x0, b.rect.x0) > size*.25
                   for r in nearby):
                continue
            refs = [r.rect.x1 for r in nearby if r is not a and r is not b and
                    abs(r.rect.x0-b.rect.x0) <= size*.65 and
                    abs(r.size-size) < size*.25 and r.rect.width >= 7*size]
            if refs:
                if a.rect.x1 < max(refs)-size*1.35:
                    if allow_ragged and _ragged_continuation(a, b, nearby, refs, size):
                        yield a, b, True, True
                    continue
                uncertain = False
            else:
                # Two isolated lines have no reliable measure of column width.
                uncertain = a.rect.width < .68*width
            yield a, b, uncertain, False


_PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_HAN = re.compile(r"[\u3400-\u9fff]")
_PHONE_PRESET = r"(?<!\d)(1[3-9]\d{9})(?!\d)"


def distinct_candidates(candidates):
    """Co-located OCR duplicates cannot create another replacement."""
    accepted = {}
    for item in candidates:
        others = accepted.setdefault(item.term, [])
        if any(old.source != item.source and all(
                (x & y).get_area() >= .65 * min(x.get_area(), y.get_area())
                for x, y in zip(item.parts, old.parts)) for old in others):
            continue
        others.append(item)
        yield item


def retain_original_wraps(corrected, original):
    """Within one image, prefer measured locations for the same physical break."""
    result = list(corrected)
    for item in original:
        if not any(
            item.rule == other.rule and item.term == other.term and all(
                (a & b).get_area() >= .4 * min(a.get_area(), b.get_area())
                for a, b in zip(item.parts, other.parts)
            ) for other in corrected
        ):
            result.append(item)
    return result


def image_dividers(image, clip, scale, *, bands=None):
    """Long solid rules in a scan usually separate table cells or paragraphs."""
    import cv2
    import numpy as np
    width = image.shape[1]
    if width < 40:
        return ()
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    ink = (gray < 110).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(36, width//7), 1))
    lines = cv2.morphologyEx(ink, cv2.MORPH_OPEN, kernel)
    contours, _ = cv2.findContours(lines, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    horizontal = tuple((clip[1] + (y+h/2)/scale, clip[0]+x/scale, clip[0]+(x+w)/scale)
                       for x, y, w, h in map(cv2.boundingRect, contours) if w >= h*6)
    # A vertical rule crossing the space between two lines is a local
    # barrier. Apply it to both layouts, with the original image offset.
    return horizontal + tuple((clip[1]+y/scale, clip[0]+x/scale, clip[0]+(x+1)/scale)
                              for y, x in getattr(bands, "rulings", ()))


def _split_initials(layout, originals):
    """Use an overlapping initial as left-margin evidence for a skewed row.

    Only a verified clear gap can support a new pair. The caller retains
    the original text and coordinates for both keyword fragments.
    """
    if not 4 <= len(layout) <= 64:
        return
    singles = [s for s in layout if _HAN.fullmatch(s.text)]
    for line in layout:
        skew = originals[line.index].skew
        if not skew or skew.successor is None or len(line.text) < 6:
            continue
        x, y = line.rect.x0, line.rect.y0
        pitch = line.rect.width / len(line.text)
        leading = [s for s in singles if originals[s.index].skew
                   and abs(s.rect.y0-y) <= .25*line.size
                   and .48*pitch <= x-s.rect.x0 <= 1.3*pitch
                   and x <= s.rect.x1 < x+.8*pitch]
        if len(leading) != 1:
            continue
        area = fitz.Rect(leading[0].rect.x0, y, line.rect.x1, line.rect.y1)
        adjusted = Row(line.text, area, line.size, index=line.index)
        yield line.index, [adjusted if row is line else row for row in layout if row is not leading[0]]


def _wrap_pairs(rows, width, dividers, blocked, *, allow_ragged=False):
    """Retry only missing pairs, retaining all neighbors as column and gap guards."""
    rows = list(rows)
    skewed = rows if any(r.skew for r in rows) else ()
    if skewed:
        rows = [r for r in rows if not (r.skew and r.skew.steep)]
    retry = {row.index for row in rows if row.refined}
    paired = any(row.compact for row in rows)
    seen = set()
    deferred = {}
    for a, b, uncertain, ragged in _neighbors(rows, width, dividers, blocked, allow_ragged=allow_ragged):
        if ragged:
            deferred[a.index, b.index] = a, b
            continue
        if retry or paired or skewed:
            seen.add((a.index, b.index))
        yield a, b, uncertain, False
    tight = [row.refined or row for row in rows]
    for compact in (False, True):
        if compact and not paired or not compact and not retry:
            continue
        layout = [row.compact or row.refined or row for row in rows] if compact else tight
        for a, b, uncertain, ragged in _neighbors(layout, width, dividers, blocked, allow_ragged=allow_ragged):
            if (a.index, b.index) in seen:
                continue
            if compact:
                if a.pair is None or a.pair != b.pair:
                    continue
            elif a.index not in retry or b.index not in retry:
                continue
            if (a.rect.width < 5 * a.size or b.rect.y0 < a.rect.y1
                    or (not compact and b.rect.y0 == a.rect.y1)
                    or not _HAN.fullmatch(a.text.rstrip()[-1]) or not _HAN.fullmatch(b.text.lstrip()[0])):
                continue
            if ragged:
                deferred[a.index, b.index] = a, b
                continue
            seen.add((a.index, b.index))
            yield a, b, uncertain, True
    if skewed:
        # Compare the centres at a common x only for adjacency. Pass the original
        # rows to the locator, including whole single-glyph continuation lines.
        originals = {r.index: r for r in skewed}
        layout = []
        for row in skewed:
            if row.skew:
                area = fitz.Rect(row.rect.x0, row.skew.top, row.rect.x1, row.skew.bottom)
                row = Row(row.text, area, area.height, index=row.index)
            layout.append(row)
        for above, below, uncertain, ragged in _neighbors(layout, width, dividers, None, allow_ragged=allow_ragged):
            a, b = originals[above.index], originals[below.index]
            if (not a.skew or not b.skew or a.skew.successor != b.skew.index
                    or (a.index, b.index) in seen or (blocked and blocked(a, b))
                    or not _HAN.fullmatch(a.text.rstrip()[-1]) or not _HAN.fullmatch(b.text.lstrip()[0])):
                continue
            if ragged:
                deferred[a.index, b.index] = a, b
                continue
            seen.add((a.index, b.index))
            yield a, b, uncertain, True
        if allow_ragged:
            for index, corrected in _split_initials(layout, originals):
                for above, below, _, _ in _neighbors(corrected, width, dividers, None, allow_ragged=True):
                    if above.index != index:
                        continue
                    a, b = originals[index], originals[below.index]
                    if (not b.skew or a.skew.successor != b.skew.index or (blocked and blocked(a, b))
                            or not _HAN.fullmatch(a.text.rstrip()[-1]) or not _HAN.fullmatch(b.text.lstrip()[0])):
                        continue
                    deferred.setdefault((a.index, b.index), (a, b))
    # The original geometry and all stricter retries take priority.
    for key, (a, b) in deferred.items():
        if key not in seen:
            yield a, b, True, True


class WrapMatcher:
    """Match explicit phrases, the active phone preset and title-based names."""

    def __init__(self, keywords, rules=(), *, phone=False, normalize=False):
        self.normalize = normalize
        self.keywords = [(term, p) for term, p in keywords if len(term.strip()) > 1]
        self.names = [p for p in rules if isinstance(p, str) and "(?P<lead>" in p]
        self.phone = phone or _PHONE_PRESET in rules
        # A few spare positions preserve numeric lookarounds and typesetting spaces.
        self.window = max([12, 64 if self.names else 0] + [len(t)*2+4 for t, _ in self.keywords])
        self.active = bool(self.keywords or self.names or self.phone)
        self.suppressed = set()

    def _matches(self, left, right, *, keywords_only=False):
        n = len(left)
        text = left + right
        seen = set()
        for start, end, terms in keyword_components(text, self.keywords):
            if start < n < end:
                seen.add((start, end))
                yield start, end, terms[0], KEYWORD_RULE, tuple(terms)
        if self.normalize:
            from privacyguard.utils.text_candidates import normalized_map
            normalized, offsets = normalized_map(text)
            for term, _ in self.keywords:
                target, _ = normalized_map(term)
                cursor = 0
                while target and (at := normalized.find(target, cursor)) >= 0:
                    cursor = at + len(target)
                    start, end = offsets[at], offsets[cursor-1]+1
                    if start < n < end and (start, end) not in seen:
                        seen.add((start, end))
                        yield start, end, term, KEYWORD_RULE, (term,)
        if keywords_only:
            return
        if self.phone:
            for match in _PHONE.finditer(text):
                start, end = match.span()
                if start < n < end and (start, end) not in seen:
                    seen.add((start, end))
                    yield start, end, match.group(), "手机号码", ()
        if self.names and _HAN.match(right):
            from .person_name import find_person_names_by_pattern, PERSON_NAME_RULE_NAME
            for pattern in self.names:
                partial = []
                for name, start, end in find_person_names_by_pattern(left, pattern):
                    if end == n and len(name) <= 4:
                        self.suppressed.add(name)
                        partial.append((name, start))
                for name, start, end in find_person_names_by_pattern(text, pattern):
                    if start < n < end and (start, end) not in seen:
                        seen.add((start, end))
                        yield start, end, name, PERSON_NAME_RULE_NAME, ()
                # A following word may begin with the last character of a name.
                # Ask for review here only. Never teach the global matcher a prefix.
                for name, start in partial:
                    if (len(name) == 2 and not any(s == start for s, _ in seen)
                            and len(right) > 1 and _HAN.match(right[1])):
                        yield start, n + 1, name + right[0], PERSON_NAME_RULE_NAME, ()

    def match(self, rows, width, bounds, locate, *, source, dividers=tuple, blocked=None):
        if not self.active:
            return
        allow_ragged = source == "ocr" and bool(self.keywords)
        for a, b, uncertain, retry in _wrap_pairs(rows, width, dividers, blocked, allow_ragged=allow_ragged):
            tail, head = a.text.rstrip(), b.text.lstrip()
            left, right = tail[-self.window:], head[:self.window]
            j = len(b.text) - len(head)
            for start, end, term, rule, terms in self._matches(left, right, keywords_only=retry):
                i = len(tail) - len(left) + start
                k = j + end - len(left)
                parts = locate(a, i, len(tail)), locate(b, j, k)
                if not all(r is not None and not r.is_empty and bounds.contains(r) for r in parts):
                    continue
                after = b.text[k:]
                hint = "跨行"
                if uncertain or (after and after[0].isalnum()):
                    hint += "，可能跨段或连词"
                if source == "ocr":
                    hint += "，核对图片位置"
                yield Candidate(term, parts, rule, hint, source,
                                (a.text[max(0, i-15):i], after[:15]), terms)

    def pdf(self, page, raw=None):
        if not self.active:
            return []
        if raw is None:
            raw = page.get_text("rawdict", flags=fitz.TEXTFLAGS_RAWDICT & ~fitz.TEXT_PRESERVE_IMAGES)
        matrix = page.rotation_matrix

        def locate(row, start, end):
            cells = [c for c, t in zip(row.cells[start:end], row.text[start:end]) if not t.isspace()]
            if (not cells or any(c.is_empty or not c.is_valid for c in cells)
                    or any(not -.25*row.size <= v.x0-u.x1 <= .75*row.size
                           for u, v in zip(cells, cells[1:]))):
                return None
            area = fitz.Rect()
            for cell in cells:
                area |= cell
            return area * matrix
        return list(self.match(text_rows(raw), page.cropbox.width, page.rect, locate,
                               source="text", dividers=lambda: _dividers(page)))

    def image(self, lines, clip, scale, locate, blocked=None, image=None, dividers=(), bands=None):
        return list(self.match(ocr_rows(lines, clip, scale, bands), clip[2]-clip[0], fitz.Rect(clip),
                               locate, source="ocr", blocked=blocked,
                               dividers=lambda: image_dividers(image, clip, scale, bands=bands) if image is not None else dividers))
