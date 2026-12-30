# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""cp123: 提取预览的逻辑像素布局。空白末页和选中边框均不写进 PDF。"""

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QPixmap

from theme import Theme

from .pdf_preview import render_page


def _bands(source, parts, page_idx, zoom):
    """分隔线、选中高亮和点击共用同一组纵向区间，避免缩放取整累积。"""
    offset = sum(len(p) for p in parts[:page_idx])
    top = 0.0
    for index, seg in enumerate(parts[page_idx], offset):
        # 安全审计 v40.1.4（S2）：撤销/删页后不允许点击越界的片段。
        number = seg["src_pno"]
        if not 0 <= number < len(source):
            raise ValueError("片段来源已变更")
        height = source[number].rect.height
        bottom = top + min(height, seg["y_max"]) - max(0.0, seg["y_min"])
        if bottom <= top:
            raise ValueError("片段范围已变更")
        yield index, top * zoom, bottom * zoom
        top = bottom


def preview_page(result, source, parts, page_idx, zoom, canvas, selected, replacing):
    """cp123-fix: 左右使用相同缩放，保留长页的像素预算和不同屏幕的设备倍率。"""
    pixmap = render_page(result[page_idx], zoom, canvas)
    width = pixmap.deviceIndependentSize().width()
    bands = tuple(_bands(source, parts, page_idx, zoom))
    accent = QColor(Theme.LIGHT["primary"])
    guide = QPen(QColor("#91A9C7"), 1, Qt.PenStyle.DashLine)
    with QPainter(pixmap) as painter:
        painter.setPen(guide)
        for _, top, _ in bands[1:]:
            painter.drawLine(QPointF(0, top), QPointF(width, top))
        for pos, (index, top, bottom) in enumerate(bands):
            if index != selected and replacing != (page_idx, pos):
                continue
            color = QColor(Theme.LIGHT["warning"]) if replacing else accent
            # 短片段按实际高度限制画笔宽度，边线不能落在相邻文字上。
            stroke = min(2.0, (bottom - top) / 3.0, width / 3.0)
            painter.setPen(QPen(color, stroke))
            tint = QColor(color)
            tint.setAlpha(12)
            painter.setBrush(tint)
            painter.drawRect(QRectF(stroke / 2, top + stroke / 2, width - stroke, bottom - top - stroke))
    return pixmap, bands


def placeholder(left, page_no, failed=False):
    """cp123-fix-3: 空白结果页跟随左页大小与倍率，不复制原件像素。"""
    ref = left.pixmap()
    if ref and not ref.isNull():
        pixmap = QPixmap(ref.size())
        pixmap.setDevicePixelRatio(ref.devicePixelRatio())
    else:
        pixmap = QPixmap(400, 560)
    pixmap.fill(QColor(Theme.LIGHT["surface"]))
    bounds = QRectF(QPointF(), pixmap.deviceIndependentSize())
    if bounds.width() < 110 or bounds.height() < 65:
        return pixmap
    message = (f"结果页 {page_no}\n无法显示预览" if failed else
               f"空白结果页 {page_no}\n在左侧上下拖选\n空白页不参与导出")
    with QPainter(pixmap) as painter:
        font = QFont()
        font.setPixelSize(14 if bounds.width() >= 160 and bounds.height() >= 85 else 11)
        painter.setFont(font)
        painter.setPen(QColor(Theme.LIGHT["text_secondary"]))
        painter.drawText(bounds, Qt.AlignmentFlag.AlignCenter, message)
    return pixmap


def spread_width(window, empty_width):
    """结果页独立于原稿页，页宽以当前拼接结果为准。"""
    result = window._extract_result_doc
    index = window._extract_view_page
    if result is not None and not result.is_closed and 0 <= index < len(result):
        return result[index].rect.width
    return empty_width


def fit_dimensions(window, page):
    """主预览与提取拼接统一使用可见高度。顶栏和原文警告不算作可绘制区域。"""
    margins = window.scroll.viewportMargins()
    width = window.scroll.width() - 40
    height = window.scroll.height() - 40 - margins.top() - margins.bottom()
    paper_width = page.width
    if getattr(window, "_extract_active", False):
        paper_width += spread_width(window, page.width)
        width -= 140  # 右侧浮条、双栏间距和画布边距
    return width, height, paper_width, page.height
