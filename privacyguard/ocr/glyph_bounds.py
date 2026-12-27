# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Validate local ink boundaries independently of the OCR line rectangle."""

import math
import re

import cv2
import numpy as np

_HAN = re.compile(r"[\u3400-\u9fff]{1,8}")


def is_han_run(token):
    return isinstance(token, str) and _HAN.fullmatch(token) is not None


def _gap(profile, expected, radius):
    """Return the nearest clear interval, never a column through a stroke."""
    white = ~profile
    starts = np.flatnonzero(white & np.r_[True, ~white[:-1]])
    stops = np.flatnonzero(white & np.r_[~white[1:], True]) + 1
    if not len(starts):
        return None
    distances = np.abs((starts + stops) * .5 - expected)
    index = int(distances.argmin())
    if distances[index] > radius:
        return None
    return int((starts[index] + stops[index]) // 2)


def _cuts(ink, a, b, c, d, radius):
    profile = ink[c:d, a-radius:b+radius].any(axis=0)
    start = _gap(profile, radius, radius)
    stop = _gap(profile, b-a+radius, radius)
    if start is None or stop is None or start >= stop:
        return None
    return a-radius+start, a-radius+stop


def _edge_ok(profile, cut, previous, radius):
    # Never drop a detached mark sitting inside the original box.
    if cut <= previous or not profile[previous:cut].any():
        return True
    return bool(profile[previous-1] and profile[previous] and
                profile[max(0, previous-radius):previous].sum() >= .6*radius)


def _measure(ink, w, h, n, count):
    # Estimate sides away from neighbouring rows. Then validate the entire
    # height: a diagonal tip can extend outside the middle strip.
    x, y, u, v = n, n, n+w, n+h
    sides = _cuts(ink, x, u, y+n, v-n, n)
    if not sides:
        return None
    vertical = _cuts(ink.T, y, v, *sides, n)
    if not vertical:
        return None
    top, bottom = vertical
    if not .63*h <= bottom-top <= 1.4*h:
        return None
    sides = _cuts(ink, x, u, top, bottom, n)
    if not sides:
        return None
    left, right = sides
    local = ink[top:bottom, left:right]
    rows = np.flatnonzero(local.any(axis=1))
    cols = np.flatnonzero(local.any(axis=0))
    if not len(rows) or not .018 <= local.mean() <= .56:
        return None
    a, b = left+int(cols[0]), top+int(rows[0])
    c, d = left+int(cols[-1])+1, top+int(rows[-1])+1
    if not (.61*h <= d-b <= 1.28*h and .73*w <= c-a <= 1.15*w):
        return None
    if max(abs(a-x), abs(u-c), abs(b-y), abs(v-d)) > n+1:
        return None
    if count > 1 and np.diff(cols).max(initial=0) > .52*w/count:
        return None
    # Never move past already protected side strokes.
    if ink[top:bottom, x:left].any() or ink[top:bottom, right:u].any():
        return None
    profile = ink[:, min(x, left):max(u, right)].any(axis=1)
    if not _edge_ok(profile, top, y, n) or not _edge_ok(profile[::-1], len(profile)-bottom, n, n):
        return None
    if ink[b-1:d+1, a-1:c+1].sum() != local.sum():
        return None
    return a-1-n, b-1-n, c+1-n, d+1-n


def _row_only(ink, n, w, h):
    # Tight type can leave no vertical gap at all. A reliable horizontal
    # separation still lets us measure the height of the word on its own.
    x, u = n, n+w
    limits = _cuts(ink.T, n, n+h, x, u, n)
    if not limits:
        return None
    first, stop = limits
    profile = ink[:, x:u].any(axis=1)
    if not (_edge_ok(profile, first, n, n) and _edge_ok(profile[::-1], len(profile)-stop, n, n)):
        return None
    rows = np.flatnonzero(profile[first:stop])
    if not len(rows) or not .61*h <= rows[-1]-rows[0]+1 <= 1.28*h:
        return None
    top, bottom = first+int(rows[0]), first+int(rows[-1])+1
    if top < 1 or bottom >= len(profile) or profile[top-1] or profile[bottom]:
        return None
    return 0, top-1-n, w, bottom+1-n


def _outside_edge(gray, x):
    """Check the first excluded column for the antialiased tip of a stroke."""
    outside = gray[:, x]
    faint = (outside >= 160) & (outside < 215)
    rows = np.flatnonzero(faint)
    if not len(rows) or rows[0] < .09*len(outside) or rows[-1] > .91*len(outside):
        return False
    return (outside.min() >= 160 and np.all(gray[faint, x-1] < 185)
            and np.any(gray[faint, x-1] < 140))


def _horizontal_tips(image, bounds):
    x, y, u, v = map(round, bounds)
    crop = image[y:v, x-3:u+3]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    a, b, c, d = bounds
    if _outside_edge(gray[:, ::-1], gray.shape[1]-3):
        a = x-1
    if _outside_edge(gray, gray.shape[1]-3):
        c = u+1
    return a, b, c, d


def _crowded_row(gray, w, h, count):
    """Resolve a tall detection only between two well-separated adjacent rows."""
    pitch = w / count
    lower = .48 if count == 1 else .55
    if not lower*h <= pitch < (.9 if count == 1 else .88)*h or h < 22:
        return None
    span = gray.shape[0]
    pad = (span-h)//2
    rows = (gray[:, pad:pad+w] < 212).any(axis=1)
    gaps = np.flatnonzero(~rows & np.r_[~rows[1:], False])
    above, below = gaps[gaps < span//2], gaps[gaps > span//2]
    if not len(above) or not len(below):
        return None
    top, bottom = int(above[-1]+2), int(below[0])
    if not (.64*pitch <= bottom-top <= 1.18*pitch and
            abs(top+bottom-span) <= .4*h and top >= 4 and bottom <= span-4):
        return None
    for side in (rows[:top-2], rows[bottom+2:]):
        if side.sum() < .16*h or side.mean() < .67:
            return None
    if rows[top:bottom].mean() < .82:
        return None
    return 0, top-1-pad, w, bottom+1-pad


def _wide_endpoint(bounds, token):
    x, y, u, v = map(round, bounds)
    return len(token) == 1 and 1.44*(v-y) < u-x <= 1.5*(v-y)


def glyph_bounds(image, bounds, token, *, protect_tips=False, native=False):
    """Half-open pixel rectangle or None when a safe local cut cannot be established."""
    if not is_han_run(token) or not all(map(math.isfinite, bounds)):
        return None
    x, y, u, v = map(round, bounds)
    w, h = u-x, v-y
    if not 12 <= h <= 192:
        return None
    tall = native and len(token) == 1 and .48*h <= w < .58*h
    # A one-glyph continuation line can include a little extra paper
    # on both sides. Permit a vertical measurement only, never a wider cut.
    wide = native and _wide_endpoint(bounds, token)
    if not (tall or wide) and not .58*h <= w/len(token) <= 1.44*h:
        return None
    n = max(3, round(h*.21))
    if x < n or y < n or u+n > image.shape[1] or v+n > image.shape[0]:
        return None
    crop = image[y-n:v+n, x-n:u+n]
    if crop.ndim == 3:
        if crop.shape[2] != 3:
            return None
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        # Coloured subpixel fringes on screenshots occur in opposite pairs.
        # A real overprint leaves a consistent colour bias across the stroke.
        diff = cv2.subtract(crop[:, :, 2], crop[:, :, 0], dtype=cv2.CV_16S)
        if (np.abs(diff) > 85).mean() > .035 and (
                abs(float(diff.mean())) > 6 or (np.abs(cv2.blur(diff, (5, 3))) > 50).mean() > .025):
            return None
    else:
        gray = crop
    light = int(np.percentile(gray, 85))
    if light < 185 or light-int(gray.min()) < 70:
        return None
    ink = gray < min(232, light-28)
    if wide:
        delta = _row_only(ink, n, w, h)
        if delta is None:
            return None
        return x, y+delta[1], u, y+delta[3]
    delta = None if tall else _measure(ink, w, h, n, len(token))
    if delta is None and not tall:
        delta = _row_only(ink, n, w, h)
    if delta is None and native and w/len(token) < (.9 if len(token) == 1 else .88)*h:
        extra = round(h*.34)
        if y >= extra and v+extra <= image.shape[0] and x >= extra and u+extra <= image.shape[1]:
            area = image[y-extra:v+extra, x-extra:u+extra]
            gray = cv2.cvtColor(area, cv2.COLOR_BGR2GRAY)
            delta = _crowded_row(gray, w, h, len(token))
    if delta is None:
        if protect_tips:
            return _horizontal_tips(image, bounds)
        return None
    a, b, c, d = delta
    measured = x+a, y+b, x+c, y+d
    if protect_tips and a == 0 and c == w:
        return _horizontal_tips(image, measured)
    return measured


def ruled_bounds(image, bounds, token):
    """Locate a short Han run intersected by a vertical ruling on a native scan.

    Ignore ruling columns only when measuring the row. Retain every column
    within the final mask, including the segment under the ruling.
    """
    if not 2 <= len(token) <= 8:
        return None
    x, y, u, v = map(round, bounds)
    pitch = (u-x)/len(token)
    if not 12 <= pitch <= 128 or not .4*(v-y) <= pitch <= 1.35*(v-y):
        return None
    if image.ndim != 3 or not min(x, y, image.shape[1]-u, image.shape[0]-v) >= 2:
        return None
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    light = np.percentile(gray, 85)
    if light < 210 or gray.min() > light-85:
        return None
    ink = (gray < min(light-35, 209)).astype(np.uint8)
    height, width = ink.shape
    bars = cv2.dilate(ink, np.ones((1, 3), np.uint8)).mean(axis=0) > .86
    crossed = np.flatnonzero(bars[x:u])
    if not len(crossed) or len(crossed) > .24*(u-x):
        return None
    if (np.abs(image[:, :, 0].astype(int)-image[:, :, 2]) > 85).mean() > .035:
        return None
    strip = ink.copy()
    strip[:, cv2.dilate(bars[None].astype(np.uint8), np.ones((1, 3), np.uint8))[0] > 0] = 0
    mid = round((v+y)/2)
    busy = strip[:, x:u].sum(axis=1)
    strong = np.flatnonzero(busy >= max(2, .025*(u-x)))
    if not len(strong):
        return None
    runs = np.split(strong, np.flatnonzero(np.diff(strong) > max(2, .13*pitch))+1)
    centre = next((r for r in runs if r[0] <= mid <= r[-1]), None)
    if centre is None or not .65*pitch <= centre[-1]+1-centre[0] <= 1.22*pitch:
        return None
    top, bottom = int(centre[0]), int(centre[-1])+1
    if abs(top+bottom-mid*2) > .62*pitch or top < 2 or bottom+2 >= height:
        return None
    search = max(3, round(pitch*.42))
    if x < search or u+search > width:
        return None
    profile = ink[top:bottom].any(axis=0)
    # A broad left gutter is strong evidence that a smeared leading stroke
    # was missed. Limit the search to less than half a glyph.
    front = np.flatnonzero(profile[x-search:x+search])
    if not len(front) or front[0] < 2:
        return None
    left = x-search+int(front[0])
    if left > x+.15*pitch or left < x-.4*pitch:
        return None
    predicted = min(u, left+u-x)
    clear = np.flatnonzero(~profile & (np.abs(np.arange(width)-predicted) <= pitch*.26))
    if not len(clear):
        return None
    right = int(min(clear, key=lambda col: abs(col+.5-predicted)))
    if not .92 <= (right-left)/(u-x) <= 1.1 or abs(right-u) > pitch*.4:
        return None
    # An inward adjustment is only justified by an outer gutter and a
    # complete run. Reject wide blank holes, touching bars and partial words.
    word = profile[left:right]
    indices = np.flatnonzero(word)
    if len(indices) < 2 or np.diff(indices).max() > .48*pitch:
        return None
    if word.mean() < .67 or not word[-max(2, round(.16*pitch)):].any():
        return None
    # A sloped or double ruling may leave a narrow tail alongside the
    # detected column. Only disregard uninterrupted tails that reach the
    # crop edge. This does not exclude any pixels inside the word.
    near = cv2.dilate(bars[None].astype(np.uint8), np.ones((1, 7), np.uint8))[0] > 0
    if top >= 4:
        strip[:top, near & strip[:top].all(axis=0)] = 0
    if height-bottom >= 4:
        strip[bottom:, near & strip[bottom:].all(axis=0)] = 0
    busy = strip[:, left:right].sum(axis=1)
    while top > 2 and busy[top-1]:
        top -= 1
    while bottom < height-2 and busy[bottom]:
        bottom += 1
    if bottom-top > pitch*1.3:
        return None
    if busy[max(0, top-3):top].max(initial=0) > 2 or busy[bottom:bottom+3].max(initial=0) > 2:
        return None
    return left-.5, top-.5, right+.5, bottom+.5


def _native_edge(gray, expected):
    """Inspect a single source-pixel column at the outside edge (left view)."""
    x = round(expected)
    edge = gray[:, x]
    active = edge < 200
    # A slanted tip may extend into a column used by the neighbour at a
    # different height. Unless all marks agree on the side, retain the cut.
    outer = gray[active, x-1].astype(int)
    inner = gray[active, x+1].astype(int)
    values = edge[active].astype(int)
    # The detector can include a one-pixel fringe of the next character.
    # Only move the cut when *all* dark marks face the exterior, most end
    # here, and none get markedly darker towards the protected glyph.
    dark = values < 180
    if 1 <= dark.sum() <= len(edge)*.25 and expected >= x-.45:
        outer_ink, seam, inner_ink = outer[dark], values[dark], inner[dark]
        if (np.all(outer_ink+18 < seam) and np.all(outer_ink < 145)
                and np.all(inner_ink+15 >= seam)
                and np.count_nonzero((inner_ink >= 160) & (inner_ink >= seam+24))
                >= max(1, len(seam)-1)
                and np.all((inner_ink >= 160) | (outer_ink+45 < seam))):
            return x+1
    if (active.any() and np.all(outer+8 < values)
            and np.all((inner >= 210) | ((inner >= values+24) & (gray[active, x+2] < inner)))
            and active.sum() <= max(3, len(edge)*.20)):
        return x+1
    if (expected < x and np.all(gray[:, x-1] >= 218)):
        return expected
    if expected < x:
        outer = gray[:, x-1]
        # A fractional cut rounds outward on export. If every dark pixel
        # there continues into the neighbour and fades towards the mask,
        # stop at the native edge (no loss of an entire interior column).
        fringe = outer < 180
        if (fringe.any() and np.all(gray[fringe, x-2].astype(int)+18 < outer[fringe])
                and np.all(edge[fringe] >= 160)
                and np.all(edge[fringe] > outer[fringe].astype(int)+18)):
            return x
        marks = outer < 205
        if marks.any() and np.all(gray[marks, x-2] < outer[marks]):
            outside = gray[marks, x-2].astype(int)
            inside = edge[marks].astype(int)
            clear = inside >= 210
            if clear.all() or (clear.mean() >= .75 and np.all(inside >= outside+40)):
                return x
    if (active.any() and np.all(gray[active, x-1] >= 200)
            and np.all(gray[active, x+1] < edge[active])):
        return min(expected, x-.05)
    return expected


def _continue_stroke(gray, expected, limit):
    """Extend a cut through a dark stroke up to its first visible separation."""
    x = round(expected)
    if limit < 1 or x < 2 or x+limit+1 >= gray.shape[1]:
        return expected
    patch = gray[:, x-1:x+limit+2]
    links = ((patch[:, 1:] < 185) & (patch[:, :-1] < 185)).sum(axis=0)
    if not links[0]:
        return expected
    for delta in range(1, limit+1):
        inner = patch[:, delta]
        outer = patch[:, delta+1]
        if not links[delta]:
            return x+delta
        # Two light antialiased tips can meet. Require darker ink on
        # opposite sides and no strong stroke crossing the separation.
        if (links[delta] <= 1 and min(inner.min(), outer.min()) >= 115
                and patch[:, delta-1].min() < 80 and patch[:, delta+2].min() < 80):
            return x+delta
    return expected


def _centre_gutter(gray, cut, previous, pixels_per_point):
    """Avoid rounding a verified outer neighbour back into the painted area."""
    x = round(cut)
    if (abs(cut-x) > .01 or x < 1 or x+1 >= gray.shape[1]
            or gray[:, x-1].min() >= 150):
        return cut
    edge = gray[:, x]
    faint = edge < 210
    if not faint.any() or (edge.min() >= 185 and
                           np.all(gray[faint, x-1].astype(int)+40 < edge[faint]) and
                           np.all(gray[faint, x+1] >= 200)):
        return x+.5
    # Only after _native_edge positively identified an outside stroke. Keep
    # every source pixel centre and move by less than half an output pixel
    # even at the maximum 240 dpi. Export still rounds the entire box out.
    if cut > previous+.01 and pixels_per_point > 0:
        return cut + min(.25, pixels_per_point / 8)
    return cut


def native_bounds(image, bounds, token, *, pixels_per_point=0):
    """Keep the final half pixel inside clear gutters after native remeasurement."""
    measured = glyph_bounds(image, bounds, token, native=True)
    if measured is None:
        return None
    x, y, u, v = measured
    a, b, c, d = x+.5, y+.5, u-.5, v-.5
    grew_left = grew_right = False
    if _wide_endpoint(bounds, token):
        return bounds[0], min(b, bounds[1]), bounds[2], max(d, bounds[3])
    if x == round(bounds[0]) and u == round(bounds[2]) and x >= 3 and u+3 <= image.shape[1]:
        gray = cv2.cvtColor(image[y+1:v-1], cv2.COLOR_BGR2GRAY)
        a = _native_edge(gray, bounds[0])
        c = gray.shape[1]-_native_edge(gray[:, ::-1], gray.shape[1]-bounds[2])
        if len(token) > 1 or gray.shape[0] < 23:
            h = gray.shape[0]
            limit = 1 if len(token) == 1 else max(1, min(round(h*.32), round(h*len(token)*1.04 - (u-x))))
            if a == bounds[0]:
                start = gray.shape[1]-_continue_stroke(gray[:, ::-1], gray.shape[1]-a, limit)
                if start < a-.01:
                    a, grew_left = start, True
            if c == bounds[2]:
                end = _continue_stroke(gray, c, limit)
                if end > c+.01:
                    c, grew_right = end, True
        # When upsampling a coarse scan, a fractional cut through an
        # inward-facing stroke can leave part of the last pixel visible.
        # Finish that pixel only, without touching an extra source column.
        if 0 < pixels_per_point < 1.5:
            if a < x < bounds[0]:
                a, grew_left = x, True
            if c > u > bounds[2]:
                c, grew_right = u, True
        if not grew_left:
            a = _centre_gutter(gray, a, bounds[0], pixels_per_point)
        if not grew_right:
            c = gray.shape[1] - _centre_gutter(gray[:, ::-1], gray.shape[1]-c,
                                               gray.shape[1]-bounds[2], pixels_per_point)
    # Leave a measured cut unchanged when it already coincides with the
    # outermost native pixel. Extra rounding here can nick a tight next row.
    left, top, right, bottom = bounds
    return (left if not grew_left and a < left <= x+1 else a, top if b < top <= y+1 else b,
            right if not grew_right and c > right >= u-1 else c, bottom if d > bottom >= v-1 else d)
