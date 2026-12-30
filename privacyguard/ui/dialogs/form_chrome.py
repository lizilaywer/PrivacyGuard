# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""清风蓝表单，使用系统边框、可滚动内容和独立操作栏。"""

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from theme import Theme
from privacyguard.ui.office_style import office_rules, fit_dialog
from privacyguard.ui.sky_icons import icon
from .dialog_chrome import heading


def form_rules():
    t = Theme.LIGHT
    return office_rules() + f"""
        #formHead {{ border: none; border-bottom: 1px solid {t['border']}; }}
        #formFoot {{ border: none; border-top: 1px solid {t['border']}; }}
        #formSubtitle {{ font-size: 14px; font-weight: 600; }}
        #formScroll, #formBody {{ border: none; background: {t['surface']}; }}
        QPushButton[pgRole="link"] {{
            color: {t['primary']}; background: transparent; border: 1px solid transparent; padding: 5px 8px;
        }}
        QPushButton[pgRole="link"]:hover, QPushButton[pgRole="link"]:focus {{
            background: {t['hover']}; border-color: {t['soft_border']};
        }}
        QPushButton[pgRole="link"]:focus {{ border-color: {t['primary']}; }}
        QPushButton[pgRole="link"]:disabled {{color: {t['text_secondary']};}}
        QCheckBox {{ spacing: 8px; }}
    """


def action(label, callback, glyph="", role="", *, width=0):
    button = QPushButton(label)
    button.setAutoDefault(False)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if role:
        button.setProperty("pgRole", role)
    if glyph:
        key = {"primary": "surface", "link": "primary", "danger": "danger"}.get(role, "text")
        button.setIcon(icon(glyph, Theme.LIGHT[key]))
        button.setIconSize(QSize(17, 17))
    button.setMinimumSize(width, 36)
    button.clicked.connect(callback)
    return button


def label(text, name="", *, wrap=False):
    result = QLabel()
    result.setTextFormat(Qt.TextFormat.PlainText)
    result.setText(text)
    if name:
        result.setObjectName(name)
    result.setWordWrap(wrap)
    return result


def section(layout, name):
    frame = QFrame()
    frame.setObjectName(name)
    row = QHBoxLayout(frame)
    pad = 18 if name == "formHead" else 16
    row.setContentsMargins(24, pad, 24, pad)
    row.setSpacing(12)
    layout.addWidget(frame)
    return row


def form(dialog, glyph, width, height, extra_rules=""):
    """保留原生关闭、拖动、键盘和尺寸调整。Qt 的宽高均为逻辑像素。"""
    dialog.setStyleSheet(form_rules() + extra_rules)
    fit_dialog(dialog, width, height)
    outer = QVBoxLayout(dialog)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)
    header = section(outer, "formHead")
    title = heading(header, glyph, dialog.windowTitle(), line=False)
    dialog.windowTitleChanged.connect(title.setText)
    content = QHBoxLayout()
    content.setSpacing(0)
    outer.addLayout(content, 1)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setObjectName("formScroll")
    body = QWidget()
    body.setObjectName("formBody")
    layout = QVBoxLayout(body)
    layout.setSpacing(14)
    layout.setContentsMargins(24, 18, 24, 18)
    scroll.setWidget(body)
    content.addWidget(scroll, 1)
    footer = section(outer, "formFoot")
    return layout, footer, content, scroll
