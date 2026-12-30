# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Geometry and painting-order evidence for repeated, unnamed text overlays.

The text device supplies exact styling and positions. Only when there is a
plausible repeat do we ask the bounds device about the rest of the page.
Neither device needs a raster copy or OCR. The editor still has to isolate
the repeated PDF operations and verify everything else.
"""
from collections import Counter, defaultdict
import math
import re

import fitz

from .pdf_paint import paint_log as _paint_log
from .watermark_table import cell_labels
from .watermark_tiles import appearance, identity, is_record

_MAX_LINES = 8192
_MAX_GROUPS = 8
_MAX_REPEAT = 512
_MIN_SLOPE = .25  # about 15 degrees from either paper axis


def _bands(points, tolerance):
    """Recognize aligned and staggered rows, including a transposed layout."""
    rows = []
    for x, y in sorted(points, key=lambda p: p[1]):
        if not rows or y - rows[-1][0] > tolerance:
            rows.append((y, []))
        rows[-1][1].append(x)
    if len(rows) < 2 or min(len(xs) for _, xs in rows) < 2:
        return False
    widths = [len(xs) for _, xs in rows]
    if max(widths) - min(widths) > 1:
        return False
    for _, xs in rows:
        xs.sort()
    if not _spaced([b[0]-a[0] for a, b in zip(rows, rows[1:])]):
        return False
    gaps = [b-a for _, xs in rows for a, b in zip(xs, xs[1:])]
    if not _spaced(gaps):
        return False
    # A stagger may shift by part of one pitch, but every other row
    # must return to the same columns.
    pitch = sum(gaps) / len(gaps)
    if max(widths) != min(widths):
        # A shorter *aligned* row is a missing tile, not a stagger.
        for (_, a), (_, b) in zip(rows, rows[1:]):
            if len(a) != len(b) and abs((a[0]+a[-1]) - (b[0]+b[-1])) > pitch*.26:
                return False
    return (abs(rows[0][1][0] - rows[1][1][0]) <= .8 * pitch
            and all(abs(a[1][0]-b[1][0]) <= max(tolerance, pitch*.12)
                    for a, b in zip(rows, rows[2:])))


def _spaced(gaps):
    step = sum(gaps) / len(gaps)
    return min(gaps) >= 30 and max(abs(v-step) for v in gaps) <= step*.16


def _layout(boxes, rect, size):
    """Grade the distribution of centers, not merely the number of text draws."""
    copies = Counter(map(tuple, boxes))
    if len(set(copies.values())) != 1 or max(copies.values()) > 4:
        return None
    boxes = list(copies)
    centers = [((b[0]+b[2])*.5, (b[1]+b[3])*.5) for b in boxes]
    if len(centers) < 3:
        return None
    xs, ys = zip(*centers)
    width = (max(xs)-min(xs)) / rect.width
    height = (max(ys)-min(ys)) / rect.height
    tol = max(2., min(8., size*.18))
    if min(width, height) >= .22 and max(width, height) >= .4:
        if _bands(centers, tol) or _bands(list(zip(ys, xs)), tol):
            return "grid"
    # A central line of impressions can cross a scanned page. Exclude
    # running headers, page numbers, table borders and nearby fragments.
    if max(width, height) < .5:
        return None
    points = sorted(centers, key=lambda p: p[0] if width > height else p[1])
    start, end = points[0], points[-1]
    if (abs(start[0]+end[0]-rect.width) > .45*rect.width
            or abs(start[1]+end[1]-rect.height) > .45*rect.height):
        return None
    steps = [math.dist(a, b) for a, b in zip(points, points[1:])]
    if not _spaced(steps):
        return None
    length = math.dist(start, end)
    dx, dy = end[0]-start[0], end[1]-start[1]
    if all(abs(dx*(y-start[1])-dy*(x-start[0])) <= length*tol for x, y in points):
        return "stripe"
    return None


def _matches(a, b):
    # Glyph ink and font metric boxes differ, particularly for CJK fonts.
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return (min(w, h) > 0 and w*h >= .45 * max((a[2]-a[0])*(a[3]-a[1]),
                                                (b[2]-b[0])*(b[3]-b[1])))


def _layer(ops, boxes):
    """Locate the contiguous paint pass, not an unused image or a font entry."""
    for start, (kind, bounds) in enumerate(ops):
        if kind != "fill-text" or not _matches(bounds, boxes[0]):
            continue
        if start+len(boxes) <= len(ops) and all(
                ops[start+i][0] == kind and _matches(ops[start+i][1], b)
                for i, b in enumerate(boxes)):
            return start, start+len(boxes)
    # Some writers use many Tm positions inside one BT/ET.
    union = fitz.Rect(boxes[0])
    for b in boxes[1:]:
        union.include_rect(b)
    matches = [i for i, (kind, b) in enumerate(ops) if kind == "fill-text" and _matches(b, union)]
    if len(matches) == 1:
        return matches[0], matches[0]+1
    return None


def _directions(direction, body):
    """Use orientation relative to ordinary writing, even when the PDF itself is skewed."""
    dx, dy = direction
    same, other = 0, []
    for line in body:
        ax, ay = line["dir"]
        if abs(dx*ay - dy*ax) < .30:
            same += 1
        else:
            other.append(line)
    return same, other


def _crosses_body(lines, boxes):
    touched = set()
    for line in lines:
        body = fitz.Rect(line["bbox"])
        for j, box in enumerate(boxes):
            if body.intersects(box):
                touched.add(j)
                if len(touched) == 2:
                    return True
    return False


def _paired_captions(body, boxes, rect):
    """A borderless form may repeat a status at a fixed offset from each field."""
    if len(body) < 3 or len(boxes) < 3 or len(body) * len(boxes) > 500_000:
        return False
    offsets = Counter()
    for x0, y0, x1, y1 in set(map(tuple, boxes)):
        nearby = set()
        for line in body:
            a, b, c, d = line["bbox"]
            dx, dy = a - x0, b - y0
            if abs(dx) > rect.width * .28 or abs(dy) > rect.height * .28:
                continue
            if a < x1 and c > x0 and b < y1 and d > y0:
                continue
            nearby.add((round(dx / 4), round(dy / 4)))
        offsets.update(nearby)
    return max(offsets.values(), default=0) >= max(3, len(boxes) * .75)


def _scan_area(rect, images):
    """Recognize scans stored as bands. Repeated logos never add area twice."""
    area = rect.get_area() * .5
    if any(b.get_area() >= area for b in images):
        return True
    if not 2 <= len(images) <= 64 or sum(b.get_area() for b in images) < area:
        return False
    edges = sorted({x for b in images for x in (b.x0, b.x1)})
    covered = 0
    for left, right in zip(edges, edges[1:]):
        bottom = rect.y0
        for top, end in sorted((b.y0, b.y1) for b in images if b.x0 < right and b.x1 > left):
            covered += max(0, end-max(top, bottom)) * (right-left)
            bottom = max(bottom, end)
    return covered >= area


def _many_dividers(rect, ops):
    """Single-axis section dividers give weak evidence for a stripe of text."""
    rows, columns = set(), set()
    for kind, box in ops:
        if kind not in ("stroke-path", "fill-path"):
            continue
        x0, y0, x1, y1 = box
        width, height = (x1-x0)/rect.width, (y1-y0)/rect.height
        if width >= .20 and height <= .018:
            rows.add(round((y0+y1)/2))
        elif height >= .20 and width <= .018:
            columns.add(round((x0+x1)/2))
    return max(len(rows), len(columns)) >= 6


def _separate(lines, group, boxes, rect, ops, layout, faint, body):
    layer = _layer(ops, [lines[i]["bbox"] for i in group])
    if layer is None:
        return False
    start = layer[0]
    under, over = [], []
    for i, (kind, box) in enumerate(ops):
        if kind == "fill-image":
            clip = rect & fitz.Rect(box)
            if not clip.is_empty:
                (under if i < start else over).append(clip)
    if _scan_area(rect, over):
        return False
    scan = _scan_area(rect, under)
    # Distinguish an entire tilted form or a set of chart captions from
    # a second writing direction over the original document.
    same, other = _directions(lines[group[0]]["dir"], body)
    if same and same >= len(other):
        return False
    if scan:
        if not faint and _paired_captions(other, boxes, rect) and not _crosses_body(other, boxes):
            return False
        return faint or (layout == "grid" and len(boxes) >= 6)
    if not other:
        return False
    dividers = _many_dividers(rect, ops)
    if layout == "stripe":
        return faint and not dividers and _crosses_body(other, boxes)
    if not faint:
        # Stronger dark ink needs substantial evidence of a distinct pass.
        return len(boxes) >= 6 and len(other) >= 4 and not dividers and _crosses_body(other, boxes)
    if dividers:
        return len(boxes) >= 6 and _crosses_body(other, boxes)
    return len(boxes) >= 4 or _crosses_body(other, boxes)


def _passes(candidates, lines):
    """A writer can alternate two or three parallel rows at every position.

    Account for the entire contiguous block. Never skip interleaved body
    lines, or approve text merely because it lies near an accepted caption.
    """
    starts = {row[0][0]: row for row in candidates}
    for indices, inside, boxes, layout, faint in candidates:
        stride = indices[1] - indices[0]
        if stride == 1:
            if indices[-1]-indices[0]+1 == len(indices):
                yield indices, inside, boxes, layout, faint
            continue
        start = indices[0]
        if (stride not in (2, 3) or indices != list(range(start, start+len(indices)*stride, stride))
                or len(inside) != len(indices)):
            continue
        combined = list(inside)
        for offset in range(1, stride):
            row = starts.get(start+offset)
            if (not row or row[0] != row[1] or row[1] != [i+offset for i in indices]
                    or row[3:] != (layout, faint)):
                break
            # Unit vectors derived from different font sizes round differently.
            if math.dist(lines[start]["dir"], lines[start+offset]["dir"]) > .001:
                break
            for axis in (0, 1):
                offsets = [lines[i+offset]["bbox"][axis]-lines[i]["bbox"][axis] for i in indices]
                if max(offsets)-min(offsets) > .5:
                    break
            else:
                combined.extend(row[1])
                continue
            break
        else:
            yield sorted(combined), combined, boxes, layout, faint


def select(page, lines, existing, *, span_text, key, visible, light, stamp_ink, field, quick=False):
    """Review known tiles and add independent on-sheet overlays. Always verify off-sheet later."""
    if len(lines) < 2:
        return existing
    if len(lines) > _MAX_LINES:
        # Do not bypass the same cell check through the legacy classifier
        # when a page exceeds the evidence budget.
        return existing if len(existing) <= 1 else {}
    groups = defaultdict(list)
    rect = page.rect
    for i, line in enumerate(lines):
        if min(map(abs, line["dir"])) < _MIN_SLOPE or not visible(line):
            continue
        spans = line["spans"]
        size = max(s["size"] for s in spans)
        if not math.isfinite(size) or (i not in existing and size < max(8., min(16., min(rect.width, rect.height)*.014))):
            continue
        signature = appearance(line, span_text)
        groups[signature].append(i)
    candidates = []
    for indices in groups.values():
        if not 3 <= len(indices) <= _MAX_REPEAT or any(i in existing for i in indices):
            continue
        spans = lines[indices[0]]["spans"]
        if any(stamp_ink(s, wide_label=False) for s in spans):
            continue
        text = key("".join(map(span_text, spans)))
        # No positive wording list. Numeric fields, dates and signatures
        # must not bypass the more restrictive existing checks.
        if (not 2 <= len(text) <= 100 or "\ufffd" in text or identity(text)
                or sum(c.isalpha() for c in text) < 2 or re.search(r"\d[年月日]", text)
                or (is_record(text, field) and (len(text) <= 4 or any(c.isdigit() for c in text)))):
            continue
        inside = [i for i in indices if rect.intersects(lines[i]["bbox"])]
        boxes = [lines[i]["bbox"] for i in inside]
        layout = _layout(boxes, rect, spans[0]["size"])
        if not layout:
            continue
        if len(candidates) >= _MAX_GROUPS:
            candidates.clear()
            break  # keep checking pre-classified runs against table evidence
        # Ordinary content in exactly the same slanted style makes the
        # interpretation ambiguous, even if one caption repeats.
        sample = lines[indices[0]]
        if any(not (indices[0] <= j <= indices[-1])
               and line["dir"] == sample["dir"] and line["spans"]
               and all(line["spans"][0].get(k) == spans[0].get(k)
                       for k in ("font", "size", "color", "alpha"))
               for j, line in enumerate(lines)):
            continue
        candidates.append((indices, inside, boxes, layout, all(light(s) for s in spans)))
    candidates = list(_passes(candidates, lines))
    tiled = {lines[i]["dir"] for i, kind in existing.items() if kind == "tiled"}
    repeated = {i for indices in groups.values() if len(indices) >= 2 for i in indices if i in existing}
    if not candidates and not tiled and not repeated:
        return existing
    # Do not let two overlays count as each other's ordinary body text.
    excluded = set()
    for indices, *_ in candidates:
        excluded.update(indices)
    ordinary = [(i, line) for i, line in enumerate(lines) if i not in existing
                and visible(line) and rect.intersects(line["bbox"])]
    result = existing.copy()
    if tiled:
        # A familiar organization suffix must not override evidence of
        # a page full of writing in the very same direction.
        reference = [line for _, line in ordinary]
        blocked = set()
        for direction in tiled:
            same, other = _directions(direction, reference)
            if same and same >= len(other):
                blocked.add(direction)
        result = {i: kind for i, kind in existing.items()
                  if kind != "tiled" or lines[i]["dir"] not in blocked}
        # Keep legacy in-page behavior, but never let a familiar suffix
        # bypass the off-sheet checks or count text hidden below a scan.
        for indices in groups.values():
            if not any(result.get(i) == "tiled" for i in indices):
                continue
            approved = [i for i in indices if result.get(i) in ("tiled", "label")]
            boxes = [lines[i]["bbox"] for i in approved]
            if (len(approved) != len(indices)
                    or _layout(boxes, rect, lines[indices[0]]["spans"][0]["size"])):
                result.update(dict.fromkeys(approved, "overlay"))
    try:
        ops = _paint_log(page)
    except Exception:
        return {i: kind for i, kind in result.items() if i not in repeated}
    if len(ops) > _MAX_LINES:
        return {i: kind for i, kind in result.items() if i not in repeated}
    if tiled and any(kind == "fill-image" for kind, _ in ops):
        for indices in groups.values():
            if not any(i in result and lines[i]["dir"] in tiled for i in indices):
                continue
            layer = _layer(ops, [lines[i]["bbox"] for i in indices])
            if layer and _scan_area(rect, [rect & fitz.Rect(b) for kind, b in ops[layer[1]:]
                                          if kind == "fill-image"]):
                for i in indices:
                    result.pop(i, None)
    protected = cell_labels(page, lines, groups, ops, quick=quick)
    # A run confined to separate form cells is not evidence that the body
    # shares the angle of an independent overlay crossing the table.
    body = [line for i, line in ordinary if i not in excluded and i not in protected]
    for indices, inside, boxes, layout, faint in candidates:
        if protected.isdisjoint(indices) and _separate(lines, indices, boxes, rect, ops, layout, faint, body):
            result.update(dict.fromkeys(inside, "overlay"))
    return {i: kind for i, kind in result.items() if i not in protected}
