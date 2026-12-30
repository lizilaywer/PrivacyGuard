# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""PDF 翻页和缩放常驻底栏，不参与上方工具栏的动态折叠。"""

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtWidgets import QLabel, QHBoxLayout, QPushButton, QFrame, QSizePolicy

from ..sky_icons import icon
from ..toolbar_actions import region


class DocumentBar(QFrame):
    """v40.1.6 保留底部专属空间，避免悬浮导航挡住原稿、框选和截去预览。"""

    def __init__(self, w):
        super().__init__()
        self.setObjectName("docBottomBar")
        self.setFixedHeight(54)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._state = None
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(8, 3, 8, 5)
        self.row.setSpacing(0)
        self.row.addStretch(1)
        self.panel = QFrame()
        self.panel.setObjectName("navPanel")
        body = QHBoxLayout(self.panel)
        body.setSpacing(4)
        body.setContentsMargins(14, 0, 14, 0)
        self.buttons = {}
        w.lbl_zoom = QLabel("100%")
        w.lbl_page = QLabel("0 / 0")
        for label, width in ((w.lbl_zoom, 46), (w.lbl_page, 56)):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setMinimumWidth(width)
        w.btn_zoom_out = self._mini("minus", w.zoom_out, "缩小预览")
        w.btn_zoom_in = self._mini("plus", w.zoom_in, "放大预览")
        w.btn_go_first = self._mini("first", w.go_first, "跳到第一页")
        w.btn_prev_page = self._mini("left", lambda: w.change_page(-1), "上一页")
        w.btn_next_page = self._mini("right", lambda: w.change_page(2 if w.dual_view else 1), "下一页")
        w.btn_go_last = self._mini("last", w.go_last, "跳到最后一页")
        fit = self._mini("fit", w.fit_page, "适应页面")
        separator = QFrame()
        separator.setFixedSize(1, 17)
        separator.setStyleSheet("background:#8198BD;")
        for control in (w.btn_zoom_out, w.lbl_zoom, w.btn_zoom_in, fit, separator,
                        w.btn_go_first, w.btn_prev_page, w.lbl_page, w.btn_next_page, w.btn_go_last):
            body.addWidget(control)
        self.row.addWidget(self.panel)
        self.row.addStretch(1)
        self.source = QLabel()
        self.source.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.source.setTextFormat(Qt.TextFormat.PlainText)
        self.source.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.source.setStyleSheet("color:#294765;padding-right:12px;font-size:12px;")
        self.row.addWidget(self.source, 1)
        self.hide()

    def _mini(self, glyph, slot, tip):
        button = QPushButton()
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        button.setFixedSize(30, 30)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(slot)
        self.buttons[button] = glyph
        return button

    def refresh(self, w):
        light = bool(region(w))
        offset = 154 if not light and hasattr(w, "page_rail") and not w.page_rail.isHidden() else 0
        self.row.setContentsMargins(8 + offset, 3, 8, 5)
        state = light, w.height() < 710
        if self._state == state:
            return
        self._state = state
        self.setFixedHeight(44 if state[1] else 54)
        self.source.setVisible(light)
        self.row.setStretch(0, 0 if light else 1)
        self.row.setStretch(2, 0 if light else 1)
        ink = "#203754" if light else "white"
        bg = "white" if light else "#18355D"
        canvas = "white" if light else "#E9EFF8"
        hover = "#EAF1FF" if light else "#335782"
        self.setStyleSheet(f"""
            QFrame#docBottomBar {{ background:{canvas}; }}
            QFrame#navPanel {{ background:{bg}; border-radius:{17 if state[1] else 23}px; }}
            QLabel {{ font-size:12px; font-weight:600; color:{ink}; background:transparent; }}
            QPushButton {{ background:transparent; border:1px solid transparent; border-radius:6px; padding:0; }}
            QPushButton:focus {{ border-color:#8CADFF; }}
            QPushButton:hover:enabled {{ background:{hover}; }}
        """)
        for button, glyph in self.buttons.items():
            button.setIconSize(QSize(16, 16))
            button.setIcon(icon(glyph, ink))
