# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Cooperative PDF export progress without sharing MuPDF objects with threads."""

import time

from PyQt6.QtCore import QEventLoop, Qt
from PyQt6.QtWidgets import QApplication, QDialog, QLabel, QProgressBar, QVBoxLayout

from ..office_style import apply_office_style
from .dialog_chrome import heading


class PdfExportProgress(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("正在导出 PDF")
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumWidth(360)
        apply_office_style(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 20)
        layout.setSpacing(12)
        heading(layout, "out", self.windowTitle(), dense=True)
        self.label = QLabel()
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setWordWrap(True)
        self.bar = QProgressBar()
        layout.addWidget(self.label)
        layout.addWidget(self.bar)
        self._started = time.monotonic()
        self._last_update = 0.0

    def reject(self):
        """The final write and verification are an indivisible operation."""

    def advance(self, message, completed=0, total=0):
        now = time.monotonic()
        if now - self._last_update < .04 and self.label.text() == message:
            return
        self._last_update = now
        self.label.setText(message)
        self.bar.setRange(0, total)
        self.bar.setValue(completed)
        if now - self._started >= .35 and not self.isVisible():
            self.show()
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents
                                   | QEventLoop.ProcessEventsFlag.ExcludeSocketNotifiers)
