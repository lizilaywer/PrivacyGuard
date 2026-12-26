# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Refine a horizontal OCR span at whitespace between ink strokes.

Uses only the current line's pixels, with no additional model or persistent
state. Ambiguous alignments are marked for review. If the input is unusable
the caller retains the legacy estimator and signals uncertainty to the UI.
"""

import math
import unicodedata

import cv2
import numpy as np


def _weights(text, variant, latin):
    half = 0.5 + variant * 0.09
    w = []
    for c in text:
        if unicodedata.east_asian_width(c) in "WF":
            v = 1.0
        elif c.isdecimal():
            v = half
        elif c.isspace():
            v = 0.50 - variant * 0.20
        elif c in ",.;:!|ilI":
            v = 0.50 - variant * 0.23
        elif c.isupper():
            v = 0.50 + latin * (0.28 if c in "MWO" else 0.17)
        elif c in "-":
            v = 0.50 - variant * 0.07
        else:
            v = 0.50 + variant * 0.03
        w.append(v)
    return np.asarray(w)


def _margin(c, terminal, weight):
    if c in "。，、；：":
        return (0.57 if c in "：；" else 0.65) if terminal else 0.14
    if c.isspace():
        return weight
    if c == "1" and not terminal:
        return 0.13
    return 0.065


def _estimate(text, proj):
    """Fit likely proportional / fixed advances, then prefer the nearest ink-free cuts."""
    n = len(text)
    size = len(proj)
    blanks = proj == 0
    distance = cv2.distanceTransform(blanks.astype("uint8")[None, :], cv2.DIST_L1, 3).ravel()
    best = None
    proportions = [(0, 0)]
    if any(unicodedata.east_asian_width(c) not in "WF" for c in text):
        proportions.extend([(0.5, 0.5), (1.0, 1.0)])
        if any(c.isupper() for c in text):
            proportions.extend([(1.0, 0), (1.0, 0.5), (0.5, 0)])
    for variant, latin in proportions:
        widths = _weights(text, variant, latin)
        inset = _margin(text[0], False, widths[0])
        end = _margin(text[-1], True, widths[-1])
        em = size / max(0.1, widths.sum() - inset - end)
        pred = (np.cumsum(widths)[:-1] - inset) * em
        if not pred.size:
            return np.array([0, size]), 0, em
        radius = max(2, int(min(32, em * 0.44)))
        shifts = np.arange(-radius, radius + 1)
        centers = (np.round(pred - 0.5).astype(int)[:, None] + shifts).clip(0, size - 1)
        gap = distance[centers]
        delta = np.abs(centers + 0.5 - pred[:, None]) / em
        penalty = np.maximum(0.55, np.minimum(widths[:-1], widths[1:]))
        cost = (delta / penalty[:, None]) ** 2 + np.minimum(1.0, proj[centers] / max(1.0, 0.12 * em)) * 0.5
        cost -= np.minimum(gap, em * 0.10) * (0.25 / em)
        indices = cost.argmin(axis=1)
        cuts = centers[np.arange(n - 1), indices]
        coords = np.r_[0, cuts, size]
        score = cost.min(axis=1).mean() + 0.20 * np.mean(((np.diff(coords) - np.diff(np.r_[0, pred, size])) / em) ** 2)
        if best is None or score < best[0]:
            best = (score, coords, em)
    return best[1], best[0], best[2]


def _locate(box, text, span, image):
    start, end = span
    xs, ys = zip(*box)
    left, top, right, bottom = min(xs), min(ys), max(xs), max(ys)
    height = bottom - top
    if height < 5 or right - left < height * 0.32 or abs(ys[0] - ys[1]) > 0.45 * height:
        return None
    pad = max(2, min(8, int(height * 0.12)))
    x0 = max(0, math.floor(left) - pad)
    y0 = max(0, math.floor(top) - pad)
    x1 = min(image.shape[1], math.ceil(right) + pad)
    y1 = min(image.shape[0], math.ceil(bottom) + pad)
    roi = image[y0:y1, x0:x1]
    if roi.size == 0 or (x1 - x0) * (y1 - y0) > 3_000_000:
        return None
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY) if roi.ndim == 3 else roi
    if gray.max() - int(gray.min()) < 30:
        return None
    ink = gray < 160
    if ink.mean() > 0.59:
        return None
    yy, xx = np.where(ink)
    if not len(yy):
        return None
    begin = xx.min()
    stop = xx.max() + 1
    proj = np.sum(ink[:, begin:stop], axis=0)
    # A neighboring Latin word sometimes extends a few pixels into a separate
    # number box. Drop its fragment only when every digit is still accounted for.
    if text.isascii() and text.isdecimal() and len(text) >= 4:
        starts = np.flatnonzero((proj > 0) & np.r_[True, proj[:-1] == 0])
        ends = np.flatnonzero((proj > 0) & np.r_[proj[1:] == 0, True]) + 1
        if len(starts) == len(text) + 1 and ends[0] <= pad * 2 and starts[1] - ends[0] >= max(2, pad) and begin <= 1:
            begin += int(starts[1])
            proj = proj[starts[1] :]
    boundaries, score, em = _estimate(text, proj)
    if np.any(np.diff(boundaries) <= 0):
        return None
    cut_left, cut_right = int(boundaries[start]), int(boundaries[end])
    if cut_right - cut_left < 2:
        return None
    uncertain = bool(
        score > 0.035
        or abs(ys[0] - ys[1]) > 0.12 * height
        or (start > 0 and proj[cut_left] > 0)
        or (end < len(text) and proj[cut_right] > 0)
        or gray.max() < 185
        or "□" in text
    )
    if score > 0.16 or em > 2.8 * height:
        return None
    ax = x0 + begin
    ay = y0
    # X cuts pass between adjacent glyphs. Each cut includes part of available whitespace.
    cut_left -= 1 if start == 0 else 0
    cut_right += 1 if end == len(text) else (1 if proj[cut_right] > 0 else 0)
    return (
        max(0, int(ax + cut_left)),
        max(0, int(ay + yy.min() - 1)),
        min(image.shape[1], int(ax + cut_right)),
        min(image.shape[0], int(ay + yy.max() + 2)),
    ), uncertain


def ink_sub_rect(box, text, span, image, scale):
    """Return ((x, y, width, height), review_needed) in clip-local PDF points."""
    try:
        if (
            image is None
            or not text
            or len(text) > 512
            or not 0 <= span[0] < span[1] <= len(text)
            or not math.isfinite(scale)
            or scale <= 0
            or len(box) != 4
        ):
            return None
        result = _locate(box, text, span, image)
        if result is None:
            return None
        (x0, y0, x1, y1), review = result
        return (x0 / scale, y0 / scale, (x1 - x0) / scale, (y1 - y0) / scale), review
    except (TypeError, AttributeError, RuntimeError, ValueError, IndexError, OverflowError, cv2.error):
        return None
