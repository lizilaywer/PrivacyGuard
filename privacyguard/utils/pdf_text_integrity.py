# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Verify visible glyph positions, including damaged advances in subset fonts.

All probes are run on temporary in-memory documents. Never infer an approved
text deletion from an enlarged font trace alone. An alternative trigger must
remove exactly the requested glyphs and leave every other glyph in position.
"""

from collections import defaultdict
import math

import fitz

from .pdf_structure import PDF_ENGINE_ERRORS


def glyphs(page):
    flags = fitz.TEXTFLAGS_RAWDICT & ~fitz.TEXT_PRESERVE_IMAGES
    for block in page.get_text("rawdict", flags=flags)["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                for char in span["chars"]:
                    c = char["c"]
                    if c.strip():
                        yield c, tuple(char["origin"]), fitz.Rect(char["bbox"])


def retained_glyphs(chars, areas, *, centers_only=False):
    """Only exclude characters with real overlap. Limit comparisons by row."""
    bands = defaultdict(list)
    large = []
    for area in areas:
        start, end = math.floor(area.y0 / 32), math.floor(area.y1 / 32)
        if end - start > 512:
            large.append(area)
        else:
            for n in range(start, end + 1):
                bands[n].append(area)
    for char in chars:
        box = char[2]
        mid = (box.tl + box.br) * 0.5
        if box.height > 64:
            neighbors = areas
        else:
            n = math.floor(mid.y / 32)
            neighbors = large + bands[n - 1] + bands[n] + bands[n + 1]
        if not any(area.contains(mid) or (not centers_only and (box & area).get_area() > 0.1 * box.get_area())
                   for area in neighbors):
            yield char


def same_positions(expected, observed, *, allow_extra=False):
    """Compare independent of text stream order. Account for repeated glyphs."""
    lookup = defaultdict(list)
    count = 0
    for char, (x, y), _ in observed:
        lookup[(char, math.floor(x), math.floor(y))].append((x, y))
        count += 1
    for char, (x, y), _ in expected:
        ix, iy = math.floor(x), math.floor(y)
        found = False
        for dx, dy in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            bucket = lookup.get((char, ix + dx, iy + dy))
            if not bucket:
                continue
            for i, (xx, yy) in enumerate(bucket):
                if abs(xx - x) < 0.12 and abs(yy - y) < 0.12:
                    bucket.pop(i)
                    found = True
                    break
            if found:
                count -= 1
                break
        if not found:
            return False
    return allow_extra or count == 0


def _corrected_triggers(page, areas):
    """Handle horizontal, uniquely mapped, full-character selections only."""
    if not 0 < len(areas) <= 100 or page.get_xobjects():
        return
    suspect = False
    trace = {}
    for span in page.get_texttrace():
        if span.get("type") != 0 or span.get("opacity", 1) < 0.999 or tuple(span.get("dir", ())) != (1, 0):
            return
        for codepoint, _gid, (x, y), rect in span.get("chars", ()):
            if len(trace) >= 12000 or codepoint < 0 or codepoint > 0x10FFFF:
                return
            if chr(codepoint).isspace():
                continue
            key = (chr(codepoint), round(x, 2), round(y, 2))
            if key in trace:
                return
            box = fitz.Rect(rect)
            trace[key] = box
            if box.width > 2 * max(1.0, box.height):
                suspect = True
    if not suspect:
        return
    originals = list(glyphs(page))
    if len(originals) != len(trace) or set(trace) != {(c, round(x, 2), round(y, 2)) for c, (x, y), _ in originals}:
        return
    protected = list(retained_glyphs(originals, areas))
    keep = {id(c) for c in protected}
    selected = [c for c in originals if id(c) not in keep]
    if not 0 < len(selected) <= 100 or len(selected) * len(trace) > 250000:
        return
    selected_keys = {(c, round(x, 2), round(y, 2)) for c, (x, y), _ in selected}
    triggers = []
    corrected = False
    for c, (x, y), cell in selected:
        box = trace.get((c, round(x, 2), round(y, 2)))
        if (
            box is None
            or cell.is_empty
            or not any((cell & area).get_area() >= cell.get_area() * 0.98 for area in areas)
        ):
            return
        # A trace's selection interval sometimes extends through several *other*
        # glyphs. Use only its intersection-free interior, never its full width.
        center = (cell.y0 + cell.y1) / 2
        left = max(box.x0, page.rect.x0)
        right = min(box.x1, page.rect.x1)
        for key, other in trace.items():
            if key in selected_keys or not other.y0 - 0.4 < center < other.y1 + 0.4:
                continue
            if other.x0 < box.x0:
                left = max(left, other.x1)
            else:
                right = min(right, other.x0)
        if right - left < 0.6:
            return
        corrected |= box.width > 2 * cell.width
        midpoint = (left + right) * 0.5
        triggers.append(fitz.Rect(midpoint - 0.22, center - 0.32, midpoint + 0.22, center + 0.32))
    if corrected:
        return list({tuple(t): t for t in triggers}.values()), protected


def _redact(page, areas, *, text=True, pixels=True, graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED):
    for area in areas:
        page.add_redact_annot(area, fill=False, cross_out=False)
    return page.apply_redactions(
        images=fitz.PDF_REDACT_IMAGE_PIXELS if pixels else fitz.PDF_REDACT_IMAGE_NONE,
        graphics=graphics if pixels else fitz.PDF_REDACT_LINE_ART_NONE,
        text=fitz.PDF_REDACT_TEXT_REMOVE if text else fitz.PDF_REDACT_TEXT_NONE,
    )


def _probe(page, areas):
    if next(page.annots(types=[fitz.PDF_ANNOT_REDACT]), None) is not None:
        return None
    option = _corrected_triggers(page, areas)
    if option is None:
        return None
    triggers, expected = option
    with fitz.open() as test:
        test.insert_pdf(
            page.parent, from_page=page.number, to_page=page.number, links=False, annots=False, widgets=False
        )
        work = test[0]
        if (
            _redact(work, triggers, pixels=False)
            and _redact(work, areas, text=False)
            and same_positions(expected, glyphs(work))
        ):
            return triggers
    return None


def remove_pdf_content(page, areas, *, graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED):
    """Every image is always pixel-redacted over the full requested area."""
    if not areas:
        if next(page.annots(types=[fitz.PDF_ANNOT_REDACT]), None) is not None:
            return page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_PIXELS)
        return True
    try:
        triggers = _probe(page, areas)
    except (ValueError, TypeError, KeyError, *PDF_ENGINE_ERRORS):
        triggers = None
    if triggers:
        return _redact(page, triggers, pixels=False) and _redact(page, areas, text=False, graphics=graphics)
    return _redact(page, areas, graphics=graphics)
