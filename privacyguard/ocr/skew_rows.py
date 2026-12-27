# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Measure slight, consistent skew for reviewed cross-line keyword candidates.

The deskewed coordinates are layout evidence only. Never render a mask
with them, retain the original quadrilateral for glyph location.
"""

from dataclasses import dataclass, replace
from math import isfinite
from statistics import median

import cv2
import numpy as np

from .base import OCRResult


@dataclass(frozen=True, slots=True)
class SkewBand:
    index: int
    top: float
    bottom: float
    steep: bool
    successor: int | None = None

    def display(self, scale, origin):
        return replace(self, top=origin+self.top/scale, bottom=origin+self.bottom/scale)


@dataclass(frozen=True)
class _Strip:
    index: int
    left: int
    right: int
    centre: float
    height: float
    pitch: float
    slope: float
    reliable: bool
    short: bool
    steep: bool


def _strips(results):
    for i, r in enumerate(results):
        if not isinstance(r, OCRResult) or not r.text or len(r.box) != 4:
            continue
        source = getattr(r.box, "source", None)
        xs, ys = zip(*(source or r.box))
        if not all(isfinite(v) for v in xs+ys):
            continue
        width = (xs[1]+xs[2]-xs[0]-xs[3])*.5
        height = (ys[2]+ys[3]-ys[0]-ys[1])*.5
        if width < 3 or height < 4:
            continue
        slope = (ys[1]+ys[2]-ys[0]-ys[3])*.5 / width
        word = r.text.strip()
        if not word or len(word) > 100:
            continue
        han = sum("\u3400" <= ch <= "\u9fff" for ch in word)
        pitch = width/len(word)
        credible = .95 <= r.confidence <= 1 and 8 <= pitch <= 120 and .65*pitch <= height <= 1.55*pitch
        reliable = credible and han >= max(5, .75*len(word)) and .012 <= abs(slope) <= .065
        short = credible and han == len(word) <= 3
        yield _Strip(i, round(min(xs)), round(max(xs)), sum(ys)*.25, height, pitch,
                     slope, reliable, short, source is None and abs(ys[1]-ys[0]) > .35*(max(ys)-min(ys)))


def _inspect_gap(image, left, right, middle, slope, pitch, half):
    """Only align a narrow strip around the gap. Check both kinds of table rule."""
    # Broadcasting avoids a full-page transform and the temporary dense
    # integer grids. OpenCV remap expects two single-precision coordinate maps.
    yy = np.arange(-half, half, dtype=np.float32)[:, None]
    xx = np.arange(left, right, dtype=np.float32)[None, :]
    roi = cv2.remap(image, (xx-slope*yy).astype(np.float32),
                    (middle+yy+slope*(xx-image.shape[1]*.5)).astype(np.float32),
                    cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY) if roi.ndim == 3 else roi
    ink = (gray < 155).astype(np.uint8)
    neutral = ink if roi.ndim == 2 else ink & (np.ptp(roi[:, :, :3], axis=2) <= 36)
    radius = round(.22*pitch)
    # A horizontal divider need not be centred between the rows. Inspect a
    # wider strip for long rules only, keeping the whitespace test narrow.
    for dilation, length, reach in (
        ((3, 1), (1, max(30, round(pitch*2.8))), round(.44*pitch)),
        ((1, 3), (max(12, round(pitch*1.25)), 1), radius),
    ):
        solid = cv2.morphologyEx(
            cv2.dilate(neutral, np.ones(dilation, np.uint8)), cv2.MORPH_OPEN,
            np.ones(length, np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=0,
        )
        bars = np.flatnonzero(solid[half-reach:half+reach+1].any(axis=0))
        if len(bars):
            return False, left+int(bars[len(bars)//2])
    mass = ink[half-radius:half+radius+1].sum(axis=1)
    return mass.min() <= max(3, .02*ink.shape[1]), None


def measure_skew(image, results, rulings):
    """Keep at most one plausible successor per line. Other text remains a barrier."""
    if (not 3 <= len(results) <= 512 or max(image.shape[:2]) >= 32767
            or image.shape[0]*image.shape[1] > 6_000_000):
        return {}
    strips = list(_strips(results))
    reliable = [s for s in strips if s.reliable]
    if len(reliable) < 3:
        return {}
    slope = median(s.slope for s in reliable)
    if max(abs(s.slope-slope) for s in reliable) > .008:
        return {}
    pitch = median(s.pitch for s in reliable)
    half = round(.88*pitch)
    bands = {}
    centres = {}
    for s in strips:
        centre = s.centre - slope*(s.left+s.right-image.shape[1])*.5
        h = min(s.height, pitch)
        centres[s.index] = centre
        bands[s.index] = SkewBand(s.index, centre-h*.5, centre+h*.5, s.steep)
    ordered = sorted(strips, key=lambda s: centres[s.index])
    budget = 2_000_000
    for pos, a in enumerate(ordered):
        # A detector can expand a tightly set row vertically. Such a row
        # cannot vote on the slope. Only allow it after independent lines
        # agree, with the same true whitespace and ruling checks below.
        if not a.reliable:
            row = results[a.index]
            if not (row.confidence >= .98 and 8 <= len(row.text) <= 100
                    and all("\u3400" <= c <= "\u9fff" for c in row.text)
                    and 1.55*a.pitch < a.height <= 1.65*a.pitch
                    and abs(a.slope-slope) <= .008 and .9*pitch <= a.pitch <= 1.1*pitch):
                continue
        if not .8*pitch <= a.pitch <= 1.2*pitch:
            continue
        for b in ordered[pos+1:pos+9]:
            separation = (centres[b.index]-centres[a.index])/pitch
            if separation > 1.85:
                break
            if (separation < .95 or not (b.reliable or b.short)
                    or not .65*pitch <= b.pitch <= 1.5*pitch or not .62*pitch <= b.height <= 1.6*pitch
                    or not -.65*pitch <= a.left-b.left <= 2.45*pitch):
                continue
            left = max(0, min(a.left, b.left))
            right = min(image.shape[1], max(a.right, b.right))
            pixels = 2*half*(right-left)
            if right-left < 4*pitch or pixels > 800_000 or pixels > budget:
                break
            budget -= pixels
            middle = (centres[a.index]+centres[b.index])*.5
            try:
                clear, rule = _inspect_gap(image, left, right, middle, slope, pitch, half)
            except (cv2.error, ValueError, MemoryError):
                # A failed optional measurement must not discard primary hits.
                return {}
            if rule is not None and b.left < rule < a.right:
                # A barrier between the original centres also applies to any
                # first-pass pair that would otherwise cross the same ruling.
                rulings.append(((a.centre+b.centre)*.5, rule))
            if clear:
                bands[a.index] = replace(bands[a.index], successor=b.index)
            break
    return bands if any(s.successor is not None for s in bands.values()) else {}
