# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""A non-modal, keyboard-accessible choice. No extracted names or identifiers."""

from PyQt6.QtCore import Qt, QSize
from privacyguard.ui.sky_icons import icon
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton


class WatermarkPrompt(QFrame):
    def __init__(self, parent, page_number):
        super().__init__(parent)
        self.setObjectName("watermarkPrompt")
        from privacyguard.ui.office_style import action_rules
        from theme import Theme
        t = Theme.LIGHT
        self.setStyleSheet(action_rules() + f"""
            QFrame#watermarkPrompt {{
                background: {t["hover"]}; border: 1px solid {t["soft_border"]}; border-radius: 8px;
            }}
            QFrame#watermarkPrompt QLabel {{ color: {t["text"]}; background: transparent; border: none; }}
            QFrame#watermarkPrompt QPushButton {{ padding: 5px 12px; }}
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 4, 5, 4)
        layout.setSpacing(10)
        symbol = QLabel()
        symbol.setPixmap(icon("eraser", "#2251BB").pixmap(QSize(20, 20), self.devicePixelRatioF()))
        layout.addWidget(symbol)
        self.message = QLabel(
            f"第 {page_number} 页有疑似水印，是否检查全文？", self)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setWordWrap(True)
        layout.addWidget(self.message, 1)
        self.accept = QPushButton(icon("eraser", "#FFFFFF"), "是，去水印", self)
        self.accept.setProperty("pgRole", "primary")
        self.accept.setObjectName("removeDetected")
        self.accept.setToolTip("检查全文，去除能安全分离的水印。只修改工作副本，可撤销，不改原件。")
        self.decline = QPushButton("暂不处理", self)
        self.decline.setToolTip("关闭提示，仍可从工具栏或「更多」中手动去水印。")
        for button in (self.decline, self.accept):
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            layout.addWidget(button)
