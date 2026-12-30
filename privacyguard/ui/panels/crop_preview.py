# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""截去拼接预览。只在已显示的画布上排版，绝不另开文档或缓存原文。"""

from PyQt6.QtCore import QEvent, QRectF, QPointF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen, QFont, QBrush
from PyQt6.QtWidgets import QFrame

from theme import Theme


def draw_band(painter, rect, zoom, cutting):
    """用斜纹、文字和颜色区分删除与复制，不参与文档写出。"""
    t = Theme.LIGHT
    color = QColor(t["danger"] if cutting else t["primary"])
    tint = QColor(color)
    tint.setAlpha(33)
    painter.save()
    painter.setPen(QPen(color, 1.5))
    painter.setBrush(tint)
    painter.drawRect(rect)
    if cutting:
        tint.setAlpha(62)
        painter.fillRect(rect, QBrush(tint, Qt.BrushStyle.BDiagPattern))
    label = "截去" if cutting else "提取"
    label += f"  {rect.height() / max(zoom, 1e-6):.1f} pt"
    font = QFont(painter.font())
    font.setPixelSize(12)
    font.setWeight(QFont.Weight.DemiBold)
    painter.setFont(font)
    w = painter.fontMetrics().horizontalAdvance(label) + 18
    y = rect.top() - 24 if rect.top() >= 24 else rect.top()
    tag = QRectF(max(0., rect.right() - w), y, w, 24)
    painter.fillRect(tag, color)
    painter.setPen(Qt.GlobalColor.white)
    painter.drawText(tag, Qt.AlignmentFlag.AlignCenter, label)
    painter.restore()


class CropPreview(QFrame):
    """窗口足够宽时，在文档滚动区右边显示按当前遮罩预览的上下两段。"""

    def __init__(self, canvas, scroll):
        super().__init__()
        self.canvas = canvas
        self.scroll = scroll
        self.setObjectName("cropPreview")
        self.setAccessibleName("截去区域拼接预览")
        self.setFixedWidth(214)
        self.hide()
        self._last_seam = None
        self.setStyleSheet(f"QFrame#cropPreview {{ background: white; border-left: 1px solid {Theme.LIGHT['border']}; }}")
        scroll.installEventFilter(self)
        canvas.installEventFilter(self)

    def set_active(self, enabled):
        self.canvas.cutting = enabled
        self._last_seam = None
        self._sync()

    def mark_seam(self, offset):
        self._last_seam = (self.canvas.pixmap().cacheKey(), offset)
        self.update()

    def _sync(self):
        visible = False
        if self.canvas.cutting and self.scroll.isVisible():
            width = self.scroll.width() + (0 if self.isHidden() else self.width())
            visible = width >= 1014 and self.scroll.height() >= 355
        if visible == self.isHidden():
            self.setVisible(visible)

    def eventFilter(self, obj, event):
        # 仅排队重绘。右侧不触发左侧 render_view，拖动时不重复调用 PDF 引擎。
        if obj is self.scroll and event.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.Hide):
            self._sync()
        elif obj is self.canvas and event.type() == QEvent.Type.Paint and not self.isHidden():
            self.update()
        return False

    def paintEvent(self, event):
        super().paintEvent(event)
        canvas = self.canvas
        surface = canvas.pixmap()
        if surface.isNull() or canvas.zoom_scale <= 0 or not canvas.cutting:
            return
        size = surface.deviceIndependentSize()
        w, h = size.width(), size.height()
        band = canvas.current_rect.intersected(QRectF(0, 0, w, h))
        top = band.top() if not band.isEmpty() else h
        removed = band.height() if not band.isEmpty() else 0.
        remaining = h - removed
        last = self._last_seam
        seam = top if removed else (
            last[1] * canvas.zoom_scale if last and last[0] == surface.cacheKey() else None)
        t = Theme.LIGHT
        with QPainter(self) as p:
            self._caption(p, 20, "拼接预览", t["text"], 15, bold=True)
            self._caption(p, 49, f"第 {canvas.page_index + 1} 页   ·   虚线表示接缝", t["text_secondary"])
            bottom = self.height() - 118
            p.fillRect(QRectF(14, 80, self.width() - 28, bottom - 90), QColor(t["background"]))
            if remaining >= canvas.zoom_scale:
                self._paper(p, w, remaining, top, removed, seam, bottom)
            label = f"截去 {removed / canvas.zoom_scale:.1f} pt   ·   {removed / h:.1%}" if removed else "在左侧上下拖选"
            self._caption(p, bottom, label, t["danger"] if removed else t["text_secondary"])
            self._caption(p, bottom + 27, f"剩余高度   {remaining / canvas.zoom_scale:.1f} pt", t["primary_pressed"], 13, bold=True)
            self._caption(p, bottom + 59, "仅调整工作副本，可撤销。", t["text_secondary"])
            self._caption(p, bottom + 80, "请核对接缝与遮罩位置。", t["text_secondary"])

    def _paper(self, p, width, height, top, removed, seam, bottom):
        ratio = min((self.width() - 48) / width, (bottom - 110) / height)
        x, y = (self.width() - width * ratio) / 2, (70 + bottom - height * ratio) / 2
        p.fillRect(QRectF(x, y, width * ratio, height * ratio), Qt.GlobalColor.white)
        for pos, length, offset in ((0, top, 0), (top, height - top, removed)):
            if length <= 0:
                continue
            p.save()
            p.translate(x, y)
            p.scale(ratio, ratio)
            p.setClipRect(QRectF(0, pos, width, length))
            p.translate(0., -offset)
            # 共用实际画布的底图、有效遮罩和替换字。保持片段之间的裁剪。
            self.canvas.paint_content(p)
            p.restore()
        if seam is not None and 0 < seam < height:
            p.setPen(QPen(QColor(Theme.LIGHT["danger"]), 1.3, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(x, y + seam * ratio), QPointF(x + width * ratio, y + seam * ratio))

    def _caption(self, painter, y, text, color, size=12, bold=False):
        font = QFont(self.font())
        font.setPixelSize(size)
        font.setBold(bold)
        painter.setFont(font)
        painter.setPen(QColor(color))
        painter.drawText(QRectF(16, y, self.width() - 24, 22),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
