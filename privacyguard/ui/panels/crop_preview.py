# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""截去拼接预览。只在已显示的画布上排版，绝不另开文档或缓存原文。"""

from PyQt6.QtCore import QEvent, QRectF, QPointF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen, QFont, QBrush
from PyQt6.QtWidgets import QFrame

from privacyguard.ui.sky_icons import icon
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
    w = painter.fontMetrics().horizontalAdvance(label) + 36
    y = rect.top() - 24 if rect.top() >= 24 else rect.top()
    tag = QRectF(max(0., rect.right() - w), y, w, 24)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRoundedRect(tag, 5, 5)
    icon("cut" if cutting else "take", "#FFFFFF").paint(painter, int(tag.x()) + 7, int(y) + 5, 14, 14)
    painter.setPen(Qt.GlobalColor.white)
    painter.drawText(tag.adjusted(18, 0, 0, 0), Qt.AlignmentFlag.AlignCenter, label)
    painter.restore()


class CropPreview(QFrame):
    """窗口足够宽时，在文档滚动区右边显示按当前遮罩预览的上下两段。"""

    def __init__(self, canvas, scroll):
        super().__init__()
        self.canvas = canvas
        self.scroll = scroll
        self.setObjectName("cropPreview")
        self.setAccessibleName("截去区域拼接预览")
        self.region_context = None
        self.setFixedWidth(304)
        self.hide()
        self._last_seam = None
        self.setStyleSheet(f"QFrame#cropPreview {{ background: white; border-left: 1px solid {Theme.LIGHT['border']}; }}")
        scroll.installEventFilter(self)
        canvas.installEventFilter(self)

    def set_active(self, enabled):
        self.canvas.cutting = enabled
        self._last_seam = None
        if self.region_context:
            self.region_context.refresh()
        self._sync()

    def mark_seam(self, offset):
        self._last_seam = (self.canvas.pixmap().cacheKey(), offset)
        self.update()

    def _sync(self):
        visible = False
        if self.canvas.cutting and self.scroll.isVisible():
            width = self.scroll.width() + (0 if self.isHidden() else self.width())
            visible = width >= 942 and self.scroll.height() >= 355
            wanted = 304 if width >= 1160 else 258 if width >= 1030 else 222
            if visible and self.width() != wanted:
                self.setFixedWidth(wanted)
        if visible == self.isHidden():
            self.setVisible(visible)

    def eventFilter(self, obj, event):
        # 仅排队重绘。右侧不触发左侧 render_view，拖动时不重复调用 PDF 引擎。
        if obj is self.scroll and event.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.Hide):
            self._sync()
        elif obj is self.canvas and event.type() == QEvent.Type.Paint and self.canvas.cutting:
            if not self.isHidden():
                self.update()
            if self.region_context:
                self.region_context.update_band()
        return False

    def paintEvent(self, event):
        super().paintEvent(event)
        canvas = self.canvas
        surface = canvas.pixmap()
        if surface.isNull() or canvas.zoom_scale <= 0 or not canvas.cutting:
            return
        size = surface.deviceIndependentSize()
        w, h = size.width(), size.height()
        if hasattr(canvas, "page_dimensions"):
            h = canvas.page_dimensions[1] * canvas.zoom_scale
        band = canvas.current_rect.intersected(QRectF(0, 0, w, h))
        top = band.top() if not band.isEmpty() else h
        removed = band.height() if not band.isEmpty() else 0.
        remaining = h - removed
        last = self._last_seam
        seam = top if removed else (
            last[1] * canvas.zoom_scale if last and last[0] == surface.cacheKey() else None)
        t = Theme.LIGHT
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            compact = self.height() < 540
            margin = 20 if self.width() > 256 else 14
            offset = 8 if compact else 21
            icon("cut", t["primary"]).paint(p, margin, offset + 2, 18, 18)
            self._caption(p, offset, "截去区域", t["text"], 17, True, x=margin + 26)
            p.setPen(QColor(t["border"]))
            p.drawLine(margin, 37 if compact else 60, self.width() - margin, 37 if compact else 60)
            line = 41 if compact else 76
            self._caption(p, line, "拼接预览", t["text"], 13, True, x=margin)
            self._caption(p, line, "红虚线标出接缝", t["secondary"], right=True, x=margin)
            start = line + (26 if compact else 33)
            bottom = min(start + 278, self.height() - (139 if compact else 216))
            stage = QRectF(margin, start, self.width() - 2*margin, bottom - start)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t["scroll_area"]))
            p.drawRoundedRect(stage, 8, 8)
            if remaining >= canvas.zoom_scale:
                self._paper(p, w, remaining, top, removed, seam, stage)
            self._measures(p, margin, bottom, h, removed, remaining, compact)

    def _measures(self, p, margin, bottom, height, removed, remaining, compact):
        t = Theme.LIGHT
        zoom = self.canvas.zoom_scale
        line = 25 if compact else 35
        y = bottom + (4 if compact else 15)
        self._caption(p, y, "当前页高", t["text"], 13, x=margin)
        self._caption(p, y, f"{height/zoom:.1f} pt", t["secondary"], 13, right=True, x=margin)
        self._caption(p, y + line, "将截去", t["text"], 13, x=margin)
        label = f"{removed/zoom:.1f} pt" if removed else "在左侧上下拖选"
        self._caption(p, y + line, label, t["danger"] if removed else t["secondary"], 13, right=True, x=margin)
        divider = y + line * 2
        p.setPen(QColor(t["border"]))
        p.drawLine(margin, divider, self.width() - margin, divider)
        self._caption(p, divider + 6, "预计页高", t["text"], 13, x=margin)
        self._caption(p, divider + 6, f"{remaining/zoom:.1f} pt", t["primary"], 14, True, right=True, x=margin)
        self._caption(p, divider + line + 3, "仅调整工作副本，可撤销。", t["secondary"], x=margin)
        y = self.height() - (26 if compact else 60)
        icon("info", t["secondary"]).paint(p, margin, y + 3, 16, 16)
        if not compact:
            self._caption(p, y, "保留部分随页面一起移动。", t["secondary"], x=margin + 23)
            y += 20
        self._caption(p, y, "请核对接缝与遮罩位置。", t["secondary"], x=margin + 23)

    def _paper(self, p, width, height, top, removed, seam, stage):
        ratio = min((stage.width() - 30) / width, (stage.height() - 30) / height)
        x, y = (self.width() - width * ratio) / 2, stage.center().y() - height * ratio / 2
        p.setPen(QColor(Theme.LIGHT["border"]))
        p.setBrush(Qt.GlobalColor.white)
        p.drawRect(QRectF(x - 1, y - 1, width * ratio + 2, height * ratio + 2))
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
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

    def _caption(self, painter, y, text, color, size=12, bold=False, *, x=16, right=False):
        font = QFont(self.font())
        font.setPixelSize(size)
        font.setBold(bold)
        painter.setFont(font)
        painter.setPen(QColor(color))
        align = Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft
        painter.drawText(QRectF(x, y, self.width() - 2*x, 22), Qt.AlignmentFlag.AlignVCenter | align, text)
