# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Recheck small, upright OCR hits on the original scan grid, on the PDF owner."""

import math

import cv2
import fitz
import numpy as np

from .glyph_bounds import native_bounds, is_han_run, ruled_bounds


def check_patch(image, rect):
    """Detect ink running through an edge. Return a copied crop only for small/ambiguous hits."""
    a, b, c, d = map(round, rect)
    if not 1 <= a < c < image.shape[1] or not 1 <= b < d < image.shape[0]:
        return True, None
    crop = image[b-1:d+1, a-1:c+1]
    gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
    ink = gray < 190
    rows = ink[1:-1]
    crossed = bool((rows[:, 0] & rows[:, 1]).any() or (rows[:, -1] & rows[:, -2]).any()
                   or (ink[0, 1:-1] & ink[1, 1:-1]).any() or (ink[-1, 1:-1] & ink[-2, 1:-1]).any())
    if d-b < 22 or crossed or int(gray.max())-int(gray.min()) < 130:
        return crossed, np.ascontiguousarray(crop[:, :, ::-1])
    return False, None


def verify_patches(engine, probes, stopped):
    """A second reading can add a review hint, never remove a hit or invent a replacement."""
    if not probes or stopped():
        return
    try:
        crops = []
        for pixels, _, _ in probes:
            scale = max(1., min(3., 48/pixels.shape[0]))
            enlarged = cv2.resize(pixels, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            crops.append(cv2.copyMakeBorder(enlarged, 3, 3, 3, 3, cv2.BORDER_CONSTANT, value=(255, 255, 255)))
        results = engine.recognize_lines(crops)
        if stopped():
            return
        if len(results) != len(probes):
            raise ValueError("Incomplete localized OCR")
        for (text, score), (_, expected, hit) in zip(results, probes):
            if text.strip() != expected or not .9 <= score <= 1:
                hit["review_hint"] = "图片框局部复读不确定，已保留遮罩，请核对"
    except InterruptedError:
        raise
    except Exception:
        for _, _, hit in probes:
            hit["review_hint"] = "图片框局部复查未完成，已保留遮罩，请核对"


class ScanDetail:
    """Page-local pixel budget. Never retain a document, pixmap, image or OCR text."""

    def __init__(self, page_dict, rotation=0, *, rotation_matrix=None):
        self.tiles = []
        self.remaining = 1_000_000
        self.reads = 48
        if rotation and rotation_matrix is None:
            return
        for block in page_dict.get("blocks", ()):
            if block.get("type") != 1:
                continue
            transform = block.get("transform") or ()
            if len(transform) != 6 or len(self.tiles) >= 100:
                self.tiles = []
                return
            width, shear, tilt, height, x, y = transform
            if shear or tilt or width <= 0 or height <= 0:
                self.tiles = []
                return
            sx = block.get("width", 0)/width
            sy = block.get("height", 0)/height
            if not (0 < sx <= 8 and 0 < sy <= 8 and .9 <= sx/sy <= 1.1):
                self.tiles = []
                return
            bounds = (x, y, x+width, y+height)
            if rotation:
                bounds = tuple((fitz.Rect(bounds) * rotation_matrix).normalize())
                if rotation % 180:
                    sx, sy = sy, sx
            self.tiles.append((*bounds, sx, sy))

    def locate(self, page, bounds, text, check=None, *, turn=0):
        """Return verified bounds or keep the original. No full page rerender."""
        if not self.tiles or self.reads <= 0 or not is_han_run(text):
            return None
        x0, y0, x1, y1 = bounds
        from .scan_orientation import rotate_edges
        w, h = (y1-y0, x1-x0) if turn % 180 else (x1-x0, y1-y0)
        if not .4*h*len(text) <= w <= 1.5*h*len(text) or h < 3:
            return None
        pad = max(h*.42, .5*w/len(text)) if len(text) > 1 else h*.42
        window = fitz.Rect(x0-pad, y0-pad, x1+pad, y1+pad)
        matching = [tile for tile in self.tiles if window.intersects(fitz.Rect(tile[:4]))]
        if len(matching) != 1 or not page.rect.contains(window):
            return None
        tile = matching[0]
        x, y, _, _, sx, sy = tile
        if not fitz.Rect(tile[:4]).contains(window) or not 12 <= h*sy <= 192:
            return None
        cost = (math.ceil(window.width*sx)+2)*(math.ceil(window.height*sy)+2)
        if cost > min(160_000, self.remaining):
            return None
        self.remaining -= cost
        self.reads -= 1
        matrix = fitz.Matrix(sx, sy).pretranslate(-x, -y)
        pix = page.get_pixmap(matrix=matrix, clip=window, alpha=False, annots=False)
        if pix.n != 3 or not pix.width or not pix.height:
            return None
        image = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3)
        local = ((x0-x)*sx-pix.x, (y0-y)*sy-pix.y, (x1-x)*sx-pix.x, (y1-y)*sy-pix.y)
        if turn:
            local = rotate_edges(local, pix.width, pix.height, turn)
            image = np.rot90(image, turn//90)
        measured = ruled_bounds(image, local, text)
        if measured is None and (len(text) == 1 or w >= .55*h*len(text)):
            measured = native_bounds(image[:, :, ::-1], local, text,
                                     pixels_per_point=sy if turn % 180 else sx)
        if check is not None:
            check.append(check_patch(image, measured or local))
        if measured is None:
            return None
        a, b, c, d = rotate_edges(measured, image.shape[1], image.shape[0], -turn % 360)
        return (x+(pix.x+a)/sx, y+(pix.y+b)/sy,
                x+(pix.x+c)/sx, y+(pix.y+d)/sy)
