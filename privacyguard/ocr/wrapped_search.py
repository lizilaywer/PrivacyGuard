# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Search-side adapter for the same two-part candidates used by PDF scanning."""
from collections import defaultdict
import unicodedata

import fitz

from .line_wrap import Row, distinct_candidates


def as_bounds(area):
    return (area.x0, area.y0, area.width, area.height)


def line_part(row, start, end):
    # Search-only approximation for the OCR cache. Do not reuse for masking.
    weights = [1 if unicodedata.east_asian_width(c) in "WF" else .55 for c in row.text]
    area = row.rect
    unit = area.width / sum(weights)
    return fitz.Rect(area.x0 + unit*sum(weights[:start]), area.y0,
                     min(area.x1, area.x0 + unit*sum(weights[:end])), area.y1)


def cached_wraps(matcher, cached):
    """Never infer that two lines with unknown image-block origins are adjacent."""
    if not matcher.active or not isinstance(cached, dict):
        return []
    regions = cached.get("regions") or []
    if not regions:
        return []
    blocks = defaultdict(list)
    for (start, end, (x, y, w, h)), region in zip(cached["spans"], regions):
        if h > 0 and w > 0:
            rows = blocks[region[:2]]
            band = region[2] if len(region) > 2 else ()
            row = Row(cached["text"][start:end], fitz.Rect(x, y, x+w, y+h), h, index=len(rows))
            if band:
                row.set_band(*band)
            rows.append(row)
    result = []
    for (clip, dividers), rows in blocks.items():
        result.extend(matcher.match(rows, clip[2]-clip[0], fitz.Rect(clip), line_part,
                                    source="ocr", dividers=lambda: dividers))
    return result


def wrap_results(matches):
    for item in distinct_candidates(matches):
        before, after = item.context
        yield before, item.term, after, tuple(map(as_bounds, item.parts))
