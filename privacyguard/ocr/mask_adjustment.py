# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Apply scan calibration to a located phrase in clip-local PDF coordinates."""

import math

from .text_pdf import apply_box_adjust_to_hit


def _clear_edges(image, before, after, scale):
    """Inspect only strips traversed by an edge. Keep half a pixel around ink."""
    x, y, w, h = before
    a, b, c, d = after
    left, top, right, bottom = (v * scale for v in (x, y, x + w, y + h))
    l2, t2, r2, b2 = (v * scale for v in (a, b, a + c, b + d))
    x0, y0 = min(left, l2), min(top, t2)
    x1, y1 = max(right, r2), max(bottom, b2)
    if (x0 < 0 or y0 < 0 or x1 > image.shape[1] or y1 > image.shape[0]
            or (x1 - x0) * (y1 - y0) > 3_000_000):
        return False

    def clear(old, new, inward, pixels):
        if math.isclose(old, new, rel_tol=0, abs_tol=1e-8):
            return True
        if (new - old) * inward > 0:
            new += inward * 0.5
        # Outward changes must also avoid touching neighbouring print.
        strip = pixels[math.floor(min(old, new)):math.ceil(max(old, new))]
        return strip.size > 0 and strip.min() >= 245

    rows = image[:, math.floor(x0):math.ceil(x1)]
    cols = image[math.floor(y0):math.ceil(y1)].swapaxes(0, 1)
    return (clear(left, l2, 1, cols) and clear(right, r2, -1, cols)
            and clear(top, t2, 1, rows) and clear(bottom, b2, -1, rows))


def adjust_scan_mask(bounds, image, scale, off_x, off_w, ratio, *, measured):
    """Return (bounds, review). Reject unsafe edits as a unit, never lose the hit."""
    try:
        if not (off_x or off_w or ratio):
            return bounds, False
        if not all(math.isfinite(n) for n in (*bounds, scale, off_x, off_w, ratio)) or scale <= 0:
            return bounds, True
        # cp36 F10 / cp118: positive ratio shrinks around the phrase centre.
        a, b, c, d = apply_box_adjust_to_hit(*bounds, ratio)
        candidate = (a - off_x, b, max(2.0, c - off_w) if off_w else c, d)
        if not all(math.isfinite(v) for v in candidate):
            return bounds, True
        if candidate == bounds:
            return bounds, True
        # Without reliable ink geometry, even a translation can uncover a stroke.
        if not measured or image is None or not _clear_edges(image, bounds, candidate, scale):
            return bounds, True
        return candidate, False
    except (AttributeError, IndexError, TypeError, ValueError, OverflowError):
        return bounds, True
