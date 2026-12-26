# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Read tightly spaced horizontal print where padded OCR boxes overlap.

Projection is confined to one image. Never infer words from pixels alone:
retain the original text, or ask the existing recognizer to read a missed line.
"""

from dataclasses import replace
from difflib import SequenceMatcher
import unicodedata

import cv2
import numpy as np

from .base import OCRResult


def _cjk(text):
    return sum("\u3400" <= ch <= "\u9fff" for ch in text)


def selection_text(results):
    """Join adjacent Han fragments only when a selection contains a single row."""
    fragments = []
    for result in results:
        text = getattr(result, "text", "")
        if not text:
            continue
        try:
            xs, ys = zip(*result.box)
            bounds = min(ys), min(xs), max(ys), max(xs)
        except (TypeError, ValueError, IndexError, AttributeError):
            bounds = 0, 0, 0, 0
        fragments.append((*bounds, text))

    def fallback():
        return "\n".join(r[4] for r in sorted(fragments, key=lambda r: r[:2])).strip()

    if len(fragments) < 2 or any(_cjk(s) != len(s) for *_, s in fragments):
        return fallback()
    fragments.sort(key=lambda r: r[1])
    top, _, bottom, _right, _ = fragments[0]
    height = bottom - top
    for previous, current in zip(fragments, fragments[1:]):
        y, x, end, right, _ = current
        gap = x - previous[3]
        if (
            height <= 0
            or abs(top - y) > 0.25 * height
            or abs(bottom - end) > 0.25 * height
            or right <= previous[3]
            or not -0.4 * height <= gap <= 0.35 * height
        ):
            return fallback()
    return "".join(r[4] for r in fragments)


def _strips(image):
    """Find repeated rows with a clear horizontal gap and no column gutter."""
    height, width = image.shape[:2]
    if min(width, height) < 56 or width * height > 6_000_000:
        return
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    ink = (gray < 160).astype(np.uint8)
    # Keep vertical rulings for vetoing rows across cells. Removing them only
    # in the projection lets whitespace remain visible inside a bordered form.
    bars = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((max(37, height // 22 | 1), 1), np.uint8))
    ink -= bars
    active = ink.sum(axis=1) > max(2, min(width * 0.005, 8))
    starts = np.flatnonzero(active & np.r_[True, ~active[:-1]])
    ends = np.flatnonzero(active & np.r_[~active[1:], True]) + 1
    if len(starts) > 512:
        return
    rows = []
    for top, bottom in zip(starts.tolist(), ends.tolist()):
        h = bottom - top
        if not 9 <= h <= 80 or not top or bottom == height:
            continue
        pixels = ink[top:bottom]
        xs = np.flatnonzero(pixels.any(axis=0))
        if not len(xs):
            continue
        left, right = int(xs[0]), int(xs[-1]) + 1
        if not 5 * h <= right - left <= 58 * h or np.diff(xs).max(initial=0) > 1.25 * h:
            continue
        if not 0.035 <= pixels[:, left:right].mean() <= 0.48 or bars[top:bottom, left:right].any():
            continue
        rows.append((left, top, right, bottom))
    for i, row in enumerate(rows):
        x, y, _, bottom = row
        h = bottom - y
        for other in rows[max(0, i - 1) : i] + rows[i + 1 : i + 2]:
            ox, oy, _, ob = other
            if (
                0.76 * h <= ob - oy <= 1.32 * h
                and abs(ox - x) < 2.5 * h
                and abs((ob + oy) - (bottom + y)) <= 2.95 * h
            ):
                yield row
                break


def _units(text):
    return sum(1 if unicodedata.east_asian_width(c) in "WF" else 0.5 for c in text)


def _compatible(text, bounds):
    if not 4 <= len(text) <= 100 or _cjk(text) < 0.45 * len(text):
        return False
    x, y, right, bottom = bounds
    units = _units(text)
    return 0.82 <= (right - x) / (units * (bottom - y)) <= 1.48


class MeasuredBox(tuple):
    """Four OCR corners bounded by the gaps above and below a printed row."""


def _box(bounds):
    left, top, right, bottom = bounds
    return MeasuredBox(((left, top), (right, top), (right, bottom), (left, bottom)))


def _same_row(original, text, score, patterns):
    """Permit a higher-confidence reading only if known keyword hits survive."""
    old = original.text
    if (
        not patterns
        or len(old) > 100
        or score <= original.confidence
        or SequenceMatcher(None, old, text, autojunk=False).ratio() < 0.72
    ):
        return False
    for term, pattern in patterns:
        if len(pattern.findall(old)) > len(pattern.findall(text)):
            return False
        # Keep any edge that might be one half of another wrapped keyword.
        for i in range(1, min(len(term), len(old) + 1)):
            if old.endswith(term[:i]) and not text.endswith(term[:i]):
                return False
            if old.startswith(term[-i:]) and not text.startswith(term[-i:]):
                return False
    return True


def _covers_fragments(results, near, row, text, score, patterns):
    """A recovered line can replace fragments only at their actual positions."""
    x, y, right, bottom = row
    h = bottom - y
    pos = 0
    for i, left, end in sorted(near, key=lambda item: item[1]):
        prior = results[i]
        whole = abs(x - left) < h and abs(right - end) < h
        if whole and _same_row(prior, text, score, patterns):
            pos = len(text)
            continue
        found = text.find(prior.text, pos)
        while found >= 0:
            limit = found + len(prior.text)
            scale = (right - x) / _units(text)
            dx0 = x + _units(text[:found]) * scale - left
            dx1 = x + _units(text[:limit]) * scale - end
            if max(abs(dx0), abs(dx1)) <= 1.5 * h:
                pos = limit
                break
            found = text.find(prior.text, found + 1)
        else:
            return False
    return True


def recover_rows(image, results, engine, cancelled, *, enhanced=False, patterns=()):
    """Align covered rows and batch only missing ones. Never join separate clips."""
    recognize = getattr(engine, "recognize_lines", None)
    if not callable(recognize) or not results or len(results) > 512 or cancelled():
        return results
    if not any(isinstance(r, OCRResult) and _cjk(r.text) >= 4 for r in results):
        return results
    items = []
    for i, r in enumerate(results):
        if isinstance(r, OCRResult) and len(r.box) == 4:
            xs, ys = zip(*r.box)
            items.append((i, min(xs), (min(ys) + max(ys)) * 0.5, max(xs)))
    pending = []
    aligned = list(results)
    for row in _strips(image):
        x, y, right, bottom = row
        h = bottom - y
        mid = (y + bottom) * 0.5
        near = [(i, a, b) for i, a, cy, b in items if abs(mid - cy) < 0.43 * h and a < right and b > x]
        if len(near) == 1:
            i, a, b = near[0]
            r = results[i]
            if (
                not enhanced
                and abs(x - a) <= 0.75 * h
                and abs(right - b) <= 0.75 * h
                and r.confidence >= 0.9
                and _compatible(r.text, row)
            ):
                aligned[i] = replace(r, box=_box(row))
                continue
        pending.append((row, near))
    if len(pending) > 64 or sum((b - x) * (v - y) for (x, y, b, v), _ in pending) > 1_500_000:
        raise ValueError("dense row budget exceeded")
    extra = []
    for start in range(0, len(pending), 6):
        if cancelled():
            raise InterruptedError()
        batch = pending[start : start + 6]
        crops = [
            cv2.copyMakeBorder(image[y:v, x:b], 2, 2, 2, 2, cv2.BORDER_CONSTANT, value=(255, 255, 255))
            for (x, y, b, v), _ in batch
        ]
        texts = recognize(crops)
        if cancelled():
            raise InterruptedError()
        if len(texts) != len(batch):
            raise ValueError("incomplete row recognition")
        for (text, score), (row, near) in zip(texts, batch):
            if not 0.9 <= score <= 1 or not _compatible(text, row) or "□" in text or "\ufffd" in text:
                continue
            if not _covers_fragments(results, near, row, text, score, patterns):
                # Conflicting readings must not create two hits on the same line.
                # Keep the original, including any keyword only it recognized.
                if len(near) == 1:
                    i, a, b = near[0]
                    original = results[i]
                    h = row[3] - row[1]
                    if (
                        abs(row[0] - a) < h
                        and abs(row[2] - b) < h
                        and original.confidence >= 0.9
                        and _compatible(original.text, row)
                    ):
                        aligned[i] = replace(original, box=_box(row))
                continue
            for i, _, _ in near:
                aligned[i] = None
            extra.append(OCRResult(text, _box(row), [], score, "rapidocr"))
    if not extra and all(a is b for a, b in zip(aligned, results)):
        return results
    return [r for r in aligned if r is not None] + extra
