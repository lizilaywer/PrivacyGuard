# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Small, selection-scoped crops of the visible page for manual verification."""
import fitz
from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QColor, QImage, QPainter, QPen, QPixmap, QTransform


def review_preview(page, parts, width, *, require_all=False, turn=0, ink=False):
    """Use at most two small in-memory images. Never render the whole page."""
    width = max(176, min(360, int(width)))
    images = []
    for coords in parts[:2]:
        x, y, w, h = coords
        box = fitz.Rect(x, y, x + w, y + h)
        if require_all and (box.is_empty or not page.rect.contains(box)):
            return None
        area = box & page.rect
        if area.is_empty:
            continue
        margin = min(32, max(3, min(w, h) * .88))
        vertical = min(6, h*.20)
        if ink:
            # Include nearby pen strokes and the outer ring, which are easily
            # missed in the regular single-line strip.
            margin = min(22, max(8, w*.18))
            vertical = min(18, max(8, h*.28))
        if turn % 180:
            margin, vertical = min(6, w*.20), margin
        region = (area + (-margin, -vertical, margin, vertical)) & page.rect
        rw, rh = (region.height, region.width) if turn % 180 else (region.width, region.height)
        zoom = min(6., (width-2)/rw, (168 if ink and len(parts) == 1 else 72)/rh)
        if zoom <= 0:
            continue
        pix = page.get_pixmap(clip=region, matrix=fitz.Matrix(zoom, zoom),
                              colorspace=fitz.csRGB, alpha=False, annots=False)
        im = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
        pen = QPainter(im)
        try:
            pen.setPen(QPen(QColor("#d97706"), 2))
            pen.drawRect(QRectF(area.x0*zoom-pix.x, area.y0*zoom-pix.y,
                                area.width*zoom, area.height*zoom))
        finally:
            pen.end()
        images.append(im.transformed(QTransform().rotate(-turn)) if turn else im)
    if not images or (require_all and (len(images) != len(parts) or any(im.isNull() for im in images))):
        return None
    output = QPixmap(width, sum(im.height()+3 for im in images))
    output.fill(QColor("#e8edf3"))
    painter = QPainter(output)
    try:
        top = 1
        for im in images:
            painter.drawImage((width-im.width())//2, top, im)
            top += im.height()+3
    finally:
        painter.end()
    return output
