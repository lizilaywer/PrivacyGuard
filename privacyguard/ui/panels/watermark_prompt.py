# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""A non-modal, keyboard-accessible choice. No extracted names or identifiers."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton


class WatermarkPrompt(QFrame):
    def __init__(self, parent, page_number):
        super().__init__(parent)
        self.setObjectName("watermarkPrompt")
        self.setStyleSheet("""
            QFrame#watermarkPrompt {
                background: #eff6ff; border: 1px solid #cee1fc; border-radius: 8px;
            }
            QFrame#watermarkPrompt QLabel {
                color: #17375e; background: transparent; border: none;
            }
            QFrame#watermarkPrompt QPushButton {
                border: 1px solid #b6c9e1; background: white; color: #17457b;
                border-radius: 6px; padding: 5px 13px;
            }
            QFrame#watermarkPrompt QPushButton:hover { background: #dbeafe; }
            QFrame#watermarkPrompt QPushButton#removeDetected {
                color: white; background: #1d5cd3; border-color: #1d5cd3;
            }
            QFrame#watermarkPrompt QPushButton#removeDetected:hover { background: #17459d; }
            QFrame#watermarkPrompt QPushButton:focus { border: 2px solid #102f60; }
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 4, 5, 4)
        layout.setSpacing(10)
        self.message = QLabel(
            f"第 {page_number} 页发现疑似水印，是否去除全文水印？", self)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.message, 1)
        self.accept = QPushButton("是，去水印", self)
        self.accept.setObjectName("removeDetected")
        self.accept.setToolTip("检查全文，去除能安全分离的水印。只修改工作副本，可撤销，不改原件。")
        self.decline = QPushButton("暂不处理", self)
        self.decline.setToolTip("关闭提示，仍可从工具栏或「更多」中手动去水印。")
        for button in (self.accept, self.decline):
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            layout.addWidget(button)
