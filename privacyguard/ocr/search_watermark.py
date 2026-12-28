# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Bounded, search-only alternate readings. Never feed these into mask generation."""

from .wrapped_search import cached_wraps, search_bounds, wrap_results
from privacyguard.utils.text_candidates import collect_search_hits


class SearchSupplements:
    """A page budget shared across all embedded scans. No pixels in the cache."""

    def __init__(self):
        self.blocks, self.pixels, self.rows = 2, 6_000_000, 4
        self.records = []

    def read(self, image, frame, rows, engine, cancelled, dividers=None):
        h, w = image.shape[:2]
        if (not self.blocks or not self.rows or frame.uncertain or h*w > self.pixels
                or min(h, w) < 56 or max(h, w) > 8192):
            return
        from .watermark_read import read_interference
        self.blocks -= 1
        self.pixels -= h*w
        # Reserve the remainder first. A failed recognizer may have run all crops.
        limit, self.rows = self.rows, 0
        result = read_interference(image, rows, engine, cancelled, max_rows=limit)
        if cancelled():
            raise InterruptedError()
        if result is None:
            self.rows = limit
            return
        self.rows = max(0, limit - max(result.used, len(result.rows)))
        if not result.rows:
            return
        origin = frame.upright
        parts, spans, offset = [], [], 0
        for row in result.rows[:limit]:
            xs, ys = zip(*row.box)
            a, b, c, d = result.to_source((min(xs), min(ys), max(xs), max(ys)))
            if not (0 <= a < c <= w and 0 <= b < d <= h and row.text):
                continue
            x, y, u, v = frame.to_page((origin[0]+a/2, origin[1]+b/2,
                                        origin[0]+c/2, origin[1]+d/2))
            parts.append(row.text)
            spans.append((offset, offset+len(row.text), (x, y, u-x, v-y)))
            offset += len(row.text)+1
        if not spans:
            return
        if len(spans) > 1 and dividers is None:
            from .line_wrap import image_dividers
            from .scan_lines import row_bands
            dividers = image_dividers(image, origin, 2, bands=row_bands(image, result.rows))
        # Do not store partial table rules. On dense grids permit single lines only.
        rules = tuple(dividers or ()) + result.dividers(2, origin)
        single_only = len(spans) == 1 or len(rules) > 256
        region = (origin, () if single_only else rules, None, (), None, None, frame)
        self.records.append(dict(text="\n".join(parts), spans=spans, regions=[region]*len(spans),
                                 single_only=single_only, _prior_bytes=160*len(region[1])))


def _same_area(rect, other):
    x, y, w, h = rect
    a, b, width, height = other
    dx = min(x+w, a+width)-max(x, a)
    dy = min(y+h, b+height)-max(y, b)
    return (dx >= .45*max(w, width) and dy >= .45*max(h, height)
            and dx*dy >= .65*min(w*h, width*height))


def supplementary_hits(records, matcher, keyword, normalize, seen, cancelled, owner):
    """Deduplicate in the worker. Only wrapped PyMuPDF geometry needs the owner."""
    def candidates(record):
        text = record["text"]
        for index, before, value, after in collect_search_hits(text, keyword, normalize):
            if "\n" not in text[index:index+len(value)]:
                yield before, value, after, search_bounds(record, index, value)
        if not record["single_only"] and matcher.active:
            yield from owner.call(lambda: list(wrap_results(cached_wraps(matcher, record))))

    hits = []
    for record in records:
        if cancelled():
            raise InterruptedError()
        # No concatenation across clips, passes, text layers or reading frames.
        for hit in candidates(record):
            if cancelled():
                raise InterruptedError()
            bounds = hit[-1]
            if not bounds:
                continue
            parts = (bounds,) if len(bounds) == 4 else bounds
            if any(len(old) == len(parts) and all(_same_area(a, b) for a, b in zip(old, parts))
                   for old in seen):
                continue
            seen.append(parts)
            hits.append(hit)
            if len(hits) >= 200:
                return hits
    return hits
