# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""PDF 单页导航。按当前可视区逐张预览，原稿只在文档所属线程中访问。"""

from PyQt6.QtCore import QEvent, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QAbstractScrollArea, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ..pdf_preview import render_page
from ...utils.helpers_pdf import _hit_rect
from ...utils.pdf_hits import effective_entry


class PageStrip(QAbstractScrollArea):
    """cp67 沿用网格预览像素预算。底图只缓存当前可见页，遮罩按最新复核状态重画。"""

    grid_mode = True
    pitch = 166

    def __init__(self, host):
        super().__init__()
        self.host = host
        self.total = 0
        self.current = -1
        self.cache = {}
        self.identity = None
        self.setAccessibleName("页面缩略图")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.verticalScrollBar().setSingleStep(48)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.work = QTimer(self)
        self.work.setSingleShot(True)
        self.work.timeout.connect(self._load_one)

    def discard(self):
        self.work.stop()
        self.identity = None
        self.current = -1
        self.cache.clear()
        self.viewport().update()

    def sync(self, total):
        doc = self.host.doc
        identity = id(doc), id(self.host.page_data), total, self.devicePixelRatioF()
        if identity != self.identity:
            self.discard()
            self.identity = identity
        self.total = total
        height = self.viewport().height()
        bar = self.verticalScrollBar()
        bar.setRange(0, max(0, total * self.pitch - height))
        bar.setPageStep(height)
        idx = self.host.current_page
        if self.current != idx and 0 <= idx < total:
            self.current = idx
            pos = idx * self.pitch
            bar.setValue(min(pos, max(bar.value(), pos + self.pitch - height)))
        self.viewport().update()

    def _visible(self):
        pos = self.verticalScrollBar().value()
        return range(pos // self.pitch, min(self.total, (pos + self.viewport().height()) // self.pitch + 1))

    def _ready(self):
        h = self.host
        return (self.isVisible() and self.identity is not None and id(h.doc) == self.identity[0]
                and id(h.page_data) == self.identity[1] and not getattr(h.doc, "is_closed", True)
                and h.current_ui_mode == "pdf" and not h.page_view_mode)

    def _load_one(self):
        if not self._ready():
            return
        visible = self._visible()
        self.cache = {i: v for i, v in self.cache.items() if i in visible}
        pending = next((i for i in visible if i not in self.cache), None)
        if pending is None:
            return
        try:
            page = self.host.doc[pending]
            zoom = min(94 / page.rect.width, 126 / page.rect.height)
            self.cache[pending] = render_page(page, zoom, self), zoom
        except Exception:
            # 坏页不反复渲染，不影响原文工作台的错误提示与导出校验。
            self.cache[pending] = None
        self.viewport().update()

    def paintEvent(self, event):
        with QPainter(self.viewport()) as painter:
            painter.fillRect(event.rect(), QColor("#F8FAFC"))
            if not self._ready():
                return
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            pos = self.verticalScrollBar().value()
            for idx in self._visible():
                self._page(painter, idx, idx * self.pitch - pos)
                if idx not in self.cache and not self.work.isActive():
                    self.work.start(24)

    def _page(self, painter, idx, y):
        center = self.viewport().width() // 2
        info = self.host.page_data.get(idx)
        item = self.cache.get(idx)
        box = QRect(center - 46, y + 7, 92, 126)
        visible = effective_entry(info) if info else {}
        if item and info is not None:
            pixmap, zoom = item
            box.setSize(pixmap.deviceIndependentSize().toSize())
            box.moveCenter(QRect(center - 46, y + 7, 92, 126).center())
            painter.save()
            painter.translate(box.topLeft())
            painter.setClipRect(0, 0, box.width(), box.height())
            painter.drawPixmap(0, 0, pixmap)
            # 原稿不能从缩略图透出。四边向外取整，文字替换在大图中显示。
            for layer in ("ocr", "manual"):
                for hit in visible.get(layer, ()):
                    r = _hit_rect(hit)
                    area = QRectF(r.x()*zoom, r.y()*zoom, r.width()*zoom, r.height()*zoom)
                    painter.fillRect(area.toAlignedRect(), self.host.current_color)
            painter.restore()
        else:
            painter.fillRect(box, QColor("white"))
        active = idx == self.current
        color = QColor("#205BD8" if active else "#D6E0EE")
        painter.setPen(QPen(color, 2 if active else 1))
        painter.drawRoundedRect(QRectF(box.adjusted(-2, -2, 2, 2)), 4, 4)
        label = QRect(center - 21, y + 138, 42, 20)
        if active:
            painter.fillRect(label, QColor("#EAF1FF"))
        painter.setPen(QColor("#205BD8" if active else "#526887"))
        painter.drawText(label, Qt.AlignmentFlag.AlignCenter, str(idx + 1))
        if any(visible.values()):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#205BD8"))
            painter.drawEllipse(center + 24, y + 145, 6, 6)
            painter.setBrush(Qt.BrushStyle.NoBrush)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._ready():
            idx = (int(event.position().y()) + self.verticalScrollBar().value()) // self.pitch
            if 0 <= idx < self.total:
                self.host.change_page(idx - self.current)
                event.accept()

    def keyPressEvent(self, event):
        step = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}.get(event.key())
        if step and self._ready():
            self.host.change_page(step)
            event.accept()
        else:
            super().keyPressEvent(event)


class PageRail(QFrame):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.setObjectName("pageRail")
        self.setFixedWidth(154)
        self.hide()
        self.setStyleSheet("""
            QFrame#pageRail {background:#F8FAFC;border-right:1px solid #D9E3EF;}
            QFrame#switch {border:1px solid #DBE4F1;background:#F3F6FA;border-radius:9px;}
            QPushButton,QLabel {border:0;color:#526887;font-size:13px;background:transparent;padding:4px;}
            QPushButton:hover, QPushButton:focus, QPushButton:checked {color:#205BD8;background:#E5EEFF;border-radius:7px;}
            QScrollBar:vertical {width:6px;background:transparent;}
            QScrollBar::handle:vertical {background:#C5D2E3;min-height:32px;border-radius:3px;}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
        """)
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 14, 0, 0)
        body.setSpacing(7)
        group = QFrame()
        group.setObjectName("switch")
        tabs = QHBoxLayout(group)
        tabs.setContentsMargins(3, 3, 3, 3)
        tabs.setSpacing(2)
        for name, action in (("页面", host.cb_page_view.click), ("书签", host.btn_bookmark.click)):
            b = QPushButton(name)
            b.setFixedWidth(48)
            b.setCheckable(name == "页面")
            b.setChecked(name == "页面")
            b.setToolTip("打开页面总览" if name == "页面" else "打开书签")
            b.clicked.connect(action)
            tabs.addWidget(b)
        body.addWidget(group, 0, Qt.AlignmentFlag.AlignHCenter)
        self.listing = PageStrip(host)
        body.addWidget(self.listing, 1)
        self.count = QLabel()
        self.count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.count.setFixedHeight(42)
        self.count.setStyleSheet("border-top:1px solid #DBE4F1;background:white;")
        body.addWidget(self.count)
        for target in (host.scroll, host.bookmark_panel, host.search_panel, host.centralWidget()):
            target.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.Show, QEvent.Type.Hide, QEvent.Type.Resize):
            self.refresh()
        return False

    def refresh(self):
        h = self.host
        visible = (h.current_ui_mode == "pdf" and h.doc is not None and not getattr(h.doc, "is_closed", True)
                   and not h.scroll.isHidden() and not h.page_view_mode and not h.dual_view
                   and not getattr(h, "_extract_active", False)
                   and (not getattr(h, "_crop_active", False) or h.centralWidget().width() >= 1280)
                   and h.bookmark_panel.isHidden() and h.search_panel.isHidden()
                   and h.centralWidget().width() >= 995 and h.height() >= 565)
        self.setVisible(visible)
        if visible:
            total = len(h.doc)
            self.count.setText(f"共 {total} 页")
            self.listing.sync(total)
        elif self.listing.identity:
            self.listing.discard()
