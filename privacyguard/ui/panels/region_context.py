# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""提取、截去的固定提示栏。滚动画布保持原坐标系和原有事件路径。"""
from PyQt6.QtCore import QEvent, QMargins, QObject, QRectF, Qt, pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QToolButton

from privacyguard.ui.sky_icons import icon
from theme import Theme


def _bar(scroll, *, result=False):
    t = Theme.LIGHT
    widget = QFrame(scroll)
    widget.setObjectName("regionBar")
    widget.hide()
    row = QHBoxLayout(widget)
    row.setSpacing(9)
    row.setContentsMargins(20, 0, 18, 0)
    edge = f"border-left: 1px solid {t['outline']};" if result else ""
    _label(widget).setPixmap(icon("layers" if result else "file", t["primary"]).pixmap(18, 18))
    widget.setStyleSheet(f"""
        QFrame#regionBar {{
            background: {t['info_bar'] if result else t['background']};
            border: none; border-bottom: 1px solid {t['border']}; {edge}
        }}
        QFrame#regionBar QLabel {{
            border: none; padding: 0; background: transparent; color: {t['secondary']}; font-size: 13px;
        }}
        QFrame#regionBar QLabel#title {{color: {t['text']}; font-size: 14px; font-weight: 600;}}
        QFrame#regionBar QLabel#hint {{color: {t['primary']}; font-weight: 600;}}
        QFrame#regionBar QToolButton {{
            border: 1px solid transparent; background: transparent; color: {t['primary']};
            border-radius: 6px; padding: 0; font-size: 20px;
        }}
        QFrame#regionBar QToolButton:hover {{background: {t['hover']};}}
        QFrame#regionBar QToolButton:focus {{border-color: {t['primary']};}}
        QFrame#regionBar QToolButton:disabled {{color: {t['outline']};}}
    """)
    return widget


def _label(bar, name="", stretch=0):
    widget = QLabel()
    widget.setObjectName(name)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    if stretch:
        widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    bar.layout().addWidget(widget, stretch)
    return widget


def _turn(bar, text, tip, action):
    button = QToolButton()
    button.setIcon(icon(text, Theme.LIGHT["primary"]))
    button.setToolTip(tip)
    button.setAccessibleName(tip)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    button.setFixedSize(28, 28)
    button.clicked.connect(action)
    bar.layout().addWidget(button)
    return button


def _foot(scroll, bg, ink, line="", size=13, symbol="warning"):
    label = _GlyphLabel(scroll)
    label.symbol, label.ink = symbol, ink
    label.hide()
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setStyleSheet(f"background: {bg}; color: {ink}; font-size: {size}px; padding: 0; border: none; {line}")
    return label


class _GlyphLabel(QLabel):
    """使用真实文本，长提示换行，宽度足够时居中加图标。"""

    def paintEvent(self, event):
        super().paintEvent(event)
        x = (self.width() - self.fontMetrics().horizontalAdvance(self.text())) // 2
        if x < 32:
            return
        from PyQt6.QtGui import QPainter
        with QPainter(self) as painter:
            icon(self.symbol, self.ink).paint(painter, x - 24, (self.height() - 16)//2, 16, 16)


class RegionContext(QObject):
    """只读模式信息。结果栏翻页与原浮条共用入口，关闭模式原样还原边距。"""

    sourceChanged = pyqtSignal(str)
    rail = 76

    def __init__(self, host):
        super().__init__(host.scroll)
        self.host = host
        self.scroll = host.scroll
        host.crop_preview.region_context = self
        self.source_hint = ""
        self.original_margins = None
        self._canvas_layout = None
        self._shell_layout = None
        self.left = _bar(self.scroll)
        self.title = _label(self.left, "title")
        self.size = _label(self.left, stretch=1)
        self.hint = _label(self.left, "hint")
        self.right = _bar(self.scroll, result=True)
        self.result_title = _label(self.right, "title")
        self.count = _label(self.right, stretch=1)
        self.prev = _turn(self.right, "left", "上一结果页", lambda: host._change_view_page(-1))
        self.pages = _label(self.right)
        self.next = _turn(self.right, "right", "下一结果页", lambda: host._change_view_page(1))
        t = Theme.LIGHT
        self.target = _foot(self.scroll, t["background"], t["secondary"],
                            f"border: 1px dashed {t['outline']}; border-radius: 7px;", symbol="take")
        self.choice = _foot(self.scroll, t["scroll_area"], t["primary"], symbol="target")
        self.warning = _foot(self.scroll, t["warning_soft"], t["warning"],
                             "border-top: 1px solid #F3D6AD;")
        self.warning.setText("提取的是原文，不包含本次新增的遮罩和导出密码")
        self.warning.setWordWrap(True)
        self._mode = ""
        self.scroll.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize and self._mode:
            self.refresh()
        return False

    def refresh(self):
        host = self.host
        extracting = getattr(host, "_extract_active", False) and getattr(host, "_extract_segments", None)
        mode = "extract" if extracting else "crop" if getattr(host.canvas_left, "cutting", False) else ""
        if not mode and not self._mode:
            return
        if mode != self._mode:
            self._align_pages(mode == "extract")
        self._mode = mode
        if not mode:
            for item in (self.left, self.right, self.target, self.choice, self.warning):
                item.hide()
            if self.original_margins is not None:
                self.scroll.setViewportMargins(self.original_margins)
                self.original_margins = None
            self._source("")
            return
        if self.original_margins is None:
            self.original_margins = self.scroll.viewportMargins()
        frame = self.scroll.frameWidth()
        width = self.scroll.width() - frame * 2 - (self.rail if extracting else 0)
        half = width // 2 if extracting else width
        compact = self.scroll.height() < 520 or half < 340
        head = 36 if compact else 48
        foot = self._footer(frame + half, self.scroll.height() - frame, width - half, compact) if extracting else 0
        for bar in (self.left, self.right):
            bar.layout().itemAt(0).widget().setVisible(half >= 280)
            bar.layout().setSpacing(3 if half < 280 else 9)
            bar.layout().setContentsMargins(7 if half < 280 else 20, 0, 5 if half < 280 else 18, 0)
        self.left.setGeometry(frame, frame, half, head)
        self.left.show()
        self.right.setVisible(bool(extracting))
        page = (host.current_page or 0) + 1
        if extracting:
            self.right.setGeometry(frame + half, frame, width - half, head)
            self.title.setText("原稿")
            self.size.setText(f"第 {page} 页 / 共 {len(host.doc)} 页" if host.doc else "")
            self.hint.setText("上下拖选" if half > 280 else "")
            self._result(extracting, half)
        else:
            for item in (self.target, self.choice, self.warning):
                item.hide()
            self.title.setText(f"第 {page} 页")
            self.update_band()
            self._source("")
        margins = QMargins(0, head, self.rail if extracting else 0, foot)
        if self.scroll.viewportMargins() != margins:
            self.scroll.setViewportMargins(margins)

    def _align_pages(self, active):
        """移动两张画布本身。左页像素原点仍是控件左上角，保留框选与手势坐标。"""
        shell = getattr(self.host, "pdf_workspace_row_layout", None)
        if shell and active:
            self._shell_layout = shell.stretch(0), shell.stretch(2)
            shell.setStretch(0, 0)
            shell.setStretch(2, 0)
        elif shell and self._shell_layout is not None:
            shell.setStretch(0, self._shell_layout[0])
            shell.setStretch(2, self._shell_layout[1])
            self._shell_layout = None
        layout = getattr(self.host, "canvas_layout", None)
        if layout is None:
            return
        if active:
            self._canvas_layout = (layout.alignment(), tuple((layout.itemAt(i).alignment(), layout.stretch(i))
                                                           for i in range(2)))
            layout.setAlignment(Qt.AlignmentFlag.AlignTop)
            for i in range(2):
                layout.setStretch(i, 1)
                layout.setAlignment(layout.itemAt(i).widget(), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        elif self._canvas_layout:
            align, items = self._canvas_layout
            layout.setAlignment(align)
            for i, (position, stretch) in enumerate(items):
                layout.setAlignment(layout.itemAt(i).widget(), position)
                layout.setStretch(i, stretch)
            self._canvas_layout = None

    def _footer(self, x, bottom, width, compact):
        warn = max(36 if compact else 43, self.warning.heightForWidth(max(width - 16, 60)) + 8)
        self.warning.setGeometry(x, bottom - warn, width, warn)
        self.warning.show()
        choice_height = 0 if compact else 36
        self.choice.setVisible(bool(choice_height))
        self.choice.setGeometry(x, bottom - warn - choice_height, width, choice_height)
        h = 30 if compact else 44
        pad = max(10, min(74, (width - 360) // 2))
        foot = warn + choice_height + h + (5 if compact else 10)
        self.target.setGeometry(x + pad, bottom - foot + 4, width - 2 * pad, h)
        self.target.show()
        return foot

    def _result(self, pages, width):
        host = self.host
        index = host._extract_view_page
        replacing = host._extract_replace_target
        self.result_title.setText("提取结果" if width >= 220 else "结果")
        self.pages.setText(f"{index + 1} / {len(pages)}" if width >= 220 else f"{index+1}/{len(pages)}")
        self.pages.setToolTip("结果页 · 空白页不参与导出")
        self.count.setText(f"{sum(map(len, pages))} 个片段" if width >= 340 else "")
        self.prev.setEnabled(index > 0)
        self.next.setEnabled(index + 1 < len(pages))
        selected = host._selected_segment()
        self.target.setText(f"新片段将追加到结果页 {len(pages)}" if width >= 220 else f"追加到结果页 {len(pages)}")
        hint = "点击片段选中，右键可重新提取或调整顺序"
        source = "左侧拖选原稿，右侧查看提取结果"
        if replacing is not None:
            action = f"替换结果页 {replacing[0] + 1} 第 {replacing[1] + 1} 片"
            self.target.setText(action + (" · Esc 取消" if width >= 255 else ""))
            hint = source = "请在原稿拖选新区域，按 Esc 取消替换"
        elif selected:
            _, pos, seg = selected
            hint = f"已选第 {pos + 1} 片    ·    右键可重新提取或调整顺序"
            source = (f"来自原稿第 {seg['src_pno'] + 1} 页   ·   {seg['y_min']:.0f}–{seg['y_max']:.0f} pt"
                      f"   ·   高 {seg['y_max'] - seg['y_min']:.0f} pt")
        self._source(source)
        self.choice.setText(hint)
        self.target.setToolTip(hint)

    def _source(self, text):
        if text != self.source_hint:
            self.source_hint = text
            self.sourceChanged.emit(text)

    def update_band(self):
        """拖动只读当前画布，不加载 PDF 或复制原文。"""
        canvas = self.host.canvas_left
        pixmap = canvas.pixmap()
        if self._mode != "crop" or pixmap.isNull() or canvas.zoom_scale <= 0:
            return
        size = pixmap.deviceIndependentSize()
        zoom = canvas.zoom_scale
        width, height = getattr(canvas, "page_dimensions", (size.width()/zoom, size.height()/zoom))
        band = canvas.current_rect.intersected(QRectF(0, 0, size.width(), height*zoom))
        self.size.setText(f"{width:.0f} × {height:.0f} pt")
        self.hint.setText("上下拖选" if band.isEmpty() else
                          f"拟截去 {band.height()/zoom:.1f} pt · 约 {band.height()/(height*zoom):.0%}")
