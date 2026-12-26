# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""DPI-aware PDF display surfaces. Masks and pointers stay in logical pixels."""

import math

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPixmap

PAGE_PIXELS = 14_000_000
THUMB_PIXELS = 1_500_000
GRID_CACHE_BYTES = 40 * 1024 * 1024


def display_ratio(width, height, device_ratio, *, thumbnail=False):
    """Limit allocations for oversized pages, zoom and dense thumbnail grids."""
    if not all(math.isfinite(value) and value > 0 for value in (width, height, device_ratio)):
        raise ValueError("无效的预览页面尺寸")
    limit = THUMB_PIXELS if thumbnail else PAGE_PIXELS
    requested = max(1.0, min(2.0, device_ratio))
    ratio = min(requested, 16_000 / max(width, height), math.sqrt(limit / ((width + 1) * (height + 1))))
    # Account for renderer rounding, also for extremely narrow pages.
    if math.ceil(width * ratio) * math.ceil(height * ratio) > limit:
        ratio = min(ratio, math.sqrt(limit / ((width + 1 / ratio) * (height + 1 / ratio))))
    return ratio


def render_page(page, zoom, canvas):
    import fitz

    rect = page.rect
    ratio = display_ratio(
        rect.width * zoom,
        rect.height * zoom,
        canvas.devicePixelRatioF(),
        thumbnail=bool(getattr(canvas, "grid_mode", False)),
    )
    scale = zoom * ratio
    pixels = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csRGB, alpha=False)
    # Borrow native bytes only until Qt owns its copy. No extra Python bytes
    # allocation for the whole page and no lifetime dependence on the PDF.
    image = QImage(pixels.samples_mv, pixels.width, pixels.height, pixels.stride, QImage.Format.Format_RGB888)
    pixmap = QPixmap.fromImage(image.copy())
    if pixmap.isNull():
        raise RuntimeError("无法生成页面预览")
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def grid_cache_matches(cached, zoom, rect, canvas):
    if cached is None or abs(cached[0] - zoom) >= 1e-4:
        return False
    ratio = display_ratio(rect.width * zoom, rect.height * zoom, canvas.devicePixelRatioF(), thumbnail=True)
    return abs(cached[1].devicePixelRatio() - ratio) < 1e-5


def quick_thumbnail(previous, width, canvas):
    """Use logical width even if the cached page came from another display."""
    if previous.isNull() or width <= 0:
        return QPixmap()
    ratio = display_ratio(
        width, width * previous.height() / previous.width(), canvas.devicePixelRatioF(), thumbnail=True
    )
    pixmap = previous.scaledToWidth(max(1, round(width * ratio)), Qt.TransformationMode.FastTransformation)
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def trim_thumbnails(cache, order, maximum):
    """Restrict the decoded cache by both page count and physical byte cost."""

    def cost(pixmap):
        return pixmap.width() * pixmap.height() * max(1, pixmap.depth() // 8)

    used = sum(cost(item[1]) for item in cache.values())
    while order and (len(order) > maximum or used > GRID_CACHE_BYTES):
        old = cache.pop(order.pop(0), None)
        if old is not None:
            used -= cost(old[1])
