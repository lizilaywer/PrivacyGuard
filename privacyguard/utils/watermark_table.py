# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Protect text tied to actual table cells, not every mark on a ruled page."""
import fitz

from .pdf_paint import display_drawings

_MAX_EDGES = 4096


def _vector_rules(page):
    """Split compound paths so a whole grid drawn in one stroke is visible."""
    rows, columns = set(), set()
    w, h = page.rect.width, page.rect.height

    def edge(x, y, u, v):
        if abs(y - v) < 2 and abs(x - u) >= .045 * w:
            rows.add((round((y+v)/2), min(x, u), max(x, u)))
        elif abs(x - u) < 2 and abs(y - v) >= .03 * h:
            columns.add((round((x+u)/2), min(y, v), max(y, v)))

    for path in display_drawings(page):
        for item in path["items"]:
            if item[0] == "l":
                edge(*item[1], *item[2])
            elif item[0] == "re":
                left, top, right, bottom = item[1]
                edge(left, top, right, top)
                edge(left, bottom, right, bottom)
                edge(left, top, left, bottom)
                edge(right, top, right, bottom)
            if len(rows) + len(columns) > _MAX_EDGES:
                return None
    return rows, columns


def _pixel_rules(page):
    """Full checks only, one small grayscale view. No OCR or source image extraction."""
    import cv2
    import numpy as np

    scale = min(1.5, 800 / max(page.rect.width, page.rect.height))
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY,
                          alpha=False, annots=False)
    dark = np.frombuffer(pix.samples_mv, np.uint8).reshape(pix.height, pix.width) < 204

    def rules(mask):
        # Require continuous runs, not many unrelated text pixels in a row.
        joined = mask.copy()
        joined[1:] |= mask[:-1]
        joined[:-1] |= mask[1:]
        joined[:, 1:-1] |= joined[:, :-2] & joined[:, 2:]
        transitions = np.diff(np.pad(joined, ((0, 0), (1, 1))), axis=1)
        y, x = np.nonzero(transitions)
        good = np.flatnonzero((x[1::2] - x[::2]) >= max(18, mask.shape[1] * .065)) * 2
        return [(float(y[i])/scale, float(x[i])/scale, float(x[i+1])/scale)
                for i in good[:_MAX_EDGES]]

    # Slightly skewed dividers need not form long horizontal pixel runs.
    # Recover only closed paper cells, tolerating tiny gaps in the scanned border.
    ink = cv2.morphologyEx(dark.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    curves, tree = cv2.findContours(ink, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    cells = []
    if tree is not None:
        for i in np.flatnonzero(tree[0, :, 3] >= 0):
            contour = curves[i]
            x, y, w, h = cv2.boundingRect(contour)
            if (w >= max(18, .05 * pix.width) and h >= max(18, .05 * pix.height)
                    and cv2.contourArea(contour) >= .80 * w * h):
                cells.append(fitz.Rect(x, y, x + w, y + h) / scale)
    return (rules(dark), rules(dark.T)), cells


def _in_scanned_cells(boxes, rules, cells):
    if _in_cells(boxes, rules):
        return True
    # Do not veto a watermark crossing borders or a table in just one corner.
    enclosed = set()
    for box in boxes:
        for index, cell in enumerate(cells):
            if cell.intersects(box) and (cell & box).get_area() >= .85 * box.get_area():
                enclosed.add(index)
                break
    return len(enclosed) >= 2 and len(enclosed) * 3 >= len(boxes) * 2


def _between(rules, axis, along):
    before, after = None, None
    for pos, start, end in rules:
        if not start - 2 <= along <= end + 2:
            continue
        if pos <= axis and (before is None or pos > before[0]):
            before = (pos, start, end)
        if pos > axis and (after is None or pos < after[0]):
            after = (pos, start, end)
    return before, after


def _in_cells(boxes, rules, *, dense=False):
    rows, columns = rules
    if min(len(rows), len(columns), len(boxes)) < 2:
        return False
    if (len(rows) + len(columns)) * len(boxes) > 1_000_000:
        return True
    enclosed = set()
    centers = set()
    for box in boxes:
        x, y = (box.tl + box.br) / 2
        top, bottom = _between(rows, y, x)
        left, right = _between(columns, x, y)
        if not (top and bottom and left and right):
            continue
        # Four independent dividers elsewhere on the page are not a cell.
        if (max(top[1], bottom[1]) > left[0]+5 or min(top[2], bottom[2]) < right[0]-5
                or max(left[1], right[1]) > top[0]+5 or min(left[2], right[2]) < bottom[0]-5):
            continue
        cell = fitz.Rect(left[0], top[0], right[0], bottom[0])
        centers.add(tuple(cell))
        if (cell & box).get_area() >= .78 * box.get_area():
            enclosed.add(tuple(cell))
    # Several labels fitted to different cells are data. Real watermarks
    # may cross cell borders or fall outside a table in a corner.
    if len(enclosed) >= 2 and len(enclosed) * 3 >= len(boxes) * 2:
        return True
    # Preserve older protection of charts with densely ruled diagonal labels.
    return (dense and min(len(rows), len(columns)) >= 5 and len(centers) >= 3
            and len(centers) * 3 >= len(boxes) * 2)


def cell_labels(page, lines, groups, ops, *, quick):
    """Use one cell test for both candidate marks and competing body directions."""
    rect = page.rect
    check = []
    for indices in groups.values():
        if len(indices) < 2:
            continue
        copies = {tuple(lines[i]["bbox"]) for i in indices}
        boxes = {b for b in copies if rect.intersects(b)}
        if len(boxes) >= 2:
            check.append((indices, [fitz.Rect(b) for b in sorted(boxes)], len(copies) - len(boxes)))
    if not check:
        return set()
    vector = _vector_rules(page) if any(k in ("stroke-path", "fill-path") for k, _ in ops) else ((), ())
    images = sum((rect & fitz.Rect(b)).get_area() for k, b in ops if k == "fill-image")
    scan = images >= .45 * rect.get_area()
    pixels = None
    protected = set()
    for indices, boxes, outside in check:
        blocked = vector is None or _in_cells(boxes, vector, dense=not scan)
        # A run continuing well off the sheet is not confined to printed
        # fields. The later extension check must still prove every copy.
        if (not blocked and not quick and scan and outside < 2 and len(boxes) >= 3
                and boxes[0].width < .43 * rect.width and boxes[0].height < .43 * rect.height):
            if pixels is None:
                pixels = _pixel_rules(page)
            blocked = _in_scanned_cells(boxes, *pixels)
        if blocked:
            protected.update(indices)
    return protected
