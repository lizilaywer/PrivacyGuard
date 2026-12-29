# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Protect faint accepted lines and offer a bounded, optional second reading.

The enhancement switch never changes the detector input. Only separated
line copies go through thresholding. The source remains the geometry and
review reference and the additional readings cannot feed name propagation.
"""

import math

import cv2
import numpy as np
from PyQt6.QtCore import QRectF


def protect_faint_line(image, box, text, span, scale, original):
    """Expand a contracted mask only on an isolated, whole OCR row.

    Require blank paper on all sides and one credible line with no overprint.
    Never discard existing ink or infer a character from its length alone.
    """
    if (image is None or original is None or not original.isValid()
            or span != (0, len(text)) or not 2 <= len(text) <= 32
            or not all(c.isdecimal() or "\u3400" <= c <= "\u9fff" for c in text)):
        return original
    try:
        xs, ys = zip(*box)
        x, y = math.floor(min(xs)), math.floor(min(ys))
        r, b = math.ceil(max(xs)), math.ceil(max(ys))
        h, w = b-y, r-x
        if (not 14 <= h <= 150 or not 1.2*h <= w <= min(35*h, 1800)
                or abs(ys[0] - ys[1]) > .13*h
                or x < 0 or y < 0 or r > image.shape[1] or b > image.shape[0]
                or (original.width()*scale >= .80*w and original.height()*scale >= .66*h)):
            return original
        pixels = image[y:b, x:r]
        if pixels.dtype != np.uint8 or pixels.ndim != 3 or pixels.shape[2] != 3:
            return original
        if pixels.min() < 115 or pixels.max() < 235:
            return original
        gray = cv2.cvtColor(pixels, cv2.COLOR_BGR2GRAY)
        if (gray < 160).mean() > .004 or np.ptp(pixels, axis=2).max() > 22:
            return original
        # A few grey marks in an otherwise blank box do not justify adding
        # the entire OCR area. Require continuous evidence along both axes.
        ink = gray < min(228, int(np.median(gray)) - 27)
        if not .022 <= ink.mean() <= .33:
            return original
        xx = np.flatnonzero(ink.any(axis=0))
        yy = np.flatnonzero(ink.any(axis=1))
        # A sideways, very pale field can be measured as just its baseline.
        # Ignore a wide blank gutter only when BOTH ends agree. For vertical
        # clipping, require a full-width run and two extra blank guard rows.
        extent = xx[-1]-xx[0]+1
        collapsed = original.height()*scale < .20*h and gray.min() >= 170
        mismatch = max(abs(original.left()*scale - x - xx[0]),
                       abs(original.right()*scale - x - xx[-1] - 1))
        gutter = collapsed and mismatch < .20*h
        if min(xx[0], w-xx[-1]-1) < 2:
            return original
        if min(yy[0], h-yy[-1]-1) < 2:
            if (not collapsed or min(y, image.shape[0]-b) < 3
                    or mismatch >= .5*h or extent < .85*w
                    or min(image[y-1, x:r].min(), image[b, x:r].min()) < 228
                    or min(image[y-3:y-1, x:r].min(), image[b+1:b+3, x:r].min()) < 235):
                return original
        if (extent < (.5 if gutter else .72)*w or yy[-1]-yy[0]+1 < .57*h
                or len(xx) < .45*(extent if gutter else w) or len(yy) < .50*h
                or np.diff(xx).max(initial=0) > .75*h
                or np.diff(yy).max(initial=0) > .18*h):
            return original
        area = QRectF((x+xx[0]-1)/scale, (y+yy[0]-1)/scale,
                      (xx[-1]-xx[0]+3)/scale, (yy[-1]-yy[0]+3)/scale)
        if area.intersects(original) and not original.contains(area):
            return original.united(area)
    except (ValueError, TypeError, AttributeError, IndexError, OverflowError, cv2.error):
        pass
    return original


class EnhancedPage:
    """Separate page budget. Skip mixed directions and never rescan the whole page."""

    def __init__(self):
        self.blocks = 2
        self.pixels = 6_000_000
        self.remaining = 6
        self.proposals = []

    def read(self, worker, owner, engine, frame, pixels, records, page_bounds, issue):
        from .watermark_candidates import _matches
        from .watermark_read import read_interference

        h, w = pixels.shape[:2]
        if ((frame.uncertain and records) or not self.blocks or not self.remaining or min(w, h) < 56
                or h*w > self.pixels or worker.isInterruptionRequested()):
            return
        self.blocks -= 1
        self.pixels -= h*w
        try:
            view = read_interference(pixels, records, engine, worker.isInterruptionRequested,
                                     max_rows=self.remaining, enhance=worker.preprocess_image)
            if view is None:
                return
            self.remaining -= view.used
            if view.rows and not worker.isInterruptionRequested():
                found = _matches(worker, owner, view, frame, page_bounds, False, origin="enhance")
                if not worker.isInterruptionRequested():
                    self.proposals.extend(found)
        except InterruptedError:
            self.remaining = 0
            self.proposals.clear()
        except Exception:
            self.remaining = 0
            issue("图像增强补读未完成，已保留原图识别结果")
