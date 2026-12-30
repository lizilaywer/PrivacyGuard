# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""PDF 翻页和缩放常驻底栏，不参与上方工具栏的动态折叠。"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel, QHBoxLayout, QPushButton, QFrame, QWidget

from privacyguard.ui.office_style import button_rules
from theme import Theme


def _mini(text, slot, tip):
    button = QPushButton(text)
    button.setToolTip(tip)
    button.setAccessibleName(tip)
    button.setFixedSize(28, 24)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(slot)
    return button


def document_bar(window):
    """v40.1.6 固定显示，单页和总览共用原导航回调与控件名。"""
    bar = QWidget()
    bar.setObjectName("docBottomBar")
    bar.setFixedHeight(32)
    row = QHBoxLayout(bar)
    row.setContentsMargins(8, 1, 8, 0)
    row.setSpacing(4)
    window.lbl_zoom = QLabel("100%")
    window.lbl_page = QLabel("0 / 0")
    for label, width in ((window.lbl_zoom, 46), (window.lbl_page, 62)):
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setMinimumWidth(width)
    window.btn_zoom_out = _mini("−", window.zoom_out, "缩小预览")
    window.btn_zoom_in = _mini("+", window.zoom_in, "放大预览")
    window.btn_go_first = _mini("«", window.go_first, "跳到第一页")
    window.btn_prev_page = _mini("‹", lambda: window.change_page(-1), "上一页")
    window.btn_next_page = _mini("›", lambda: window.change_page(1 if not window.dual_view else 2), "下一页")
    window.btn_go_last = _mini("»", window.go_last, "跳到最后一页")
    separator = QFrame()
    separator.setFixedSize(1, 16)
    row.addStretch(1)
    for control in (window.btn_zoom_out, window.lbl_zoom, window.btn_zoom_in,
                    separator, window.btn_go_first, window.btn_prev_page,
                    window.lbl_page, window.btn_next_page, window.btn_go_last):
        row.addWidget(control)
    row.addStretch(1)
    t = Theme.LIGHT
    bar.setStyleSheet(button_rules(role="quiet") + f"""
        QWidget#docBottomBar {{ background: {t["surface"]}; border-top: 1px solid {t["border"]}; }}
        QFrame {{ background: {t["border"]}; }}
        QLabel {{ font-size: 12px; color: {t["text"]}; background: transparent; }}
        QPushButton {{ padding: 0; font-size: 17px; border-radius: 5px; }}
    """)
    bar.hide()
    return bar


def brand_mark():
    """共用应用标识，给窄窗留出文件名空间。"""
    label = QLabel("PG")
    label.setAccessibleName("脱敏卫士")
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setFixedSize(34, 34)
    label.setStyleSheet(f"color:white;background:{Theme.LIGHT['primary']};"
                        "font-size:15px;font-weight:700;border-radius:9px;")
    return label
