# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""A cancellable, page-at-a-time operation on the Qt PDF owner thread."""

from time import monotonic

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QProgressDialog


class WatermarkProgress(QProgressDialog):
    def __init__(self, parent):
        super().__init__("正在检查 PDF…", "取消", 0, 1000, parent)
        self.setWindowTitle("去水印")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        from ..office_style import apply_office_style
        apply_office_style(self)
        self.setMinimumWidth(360)
        self.setMinimumHeight(126)
        self.setMinimumDuration(350)
        self.setAutoClose(False)
        self.setAutoReset(False)
        self._last = 0
        self.setValue(0)

    def __enter__(self):
        return self

    def pause(self):
        # Stop Qt's delayed-show timer before asking a question or showing a warning.
        self.reset()
        self.hide()

    def __exit__(self, *_):
        self.pause()
        self.deleteLater()

    def advance(self, message, value, *, force=False):
        if self.wasCanceled():
            raise InterruptedError
        now = monotonic()
        if not force and now - self._last < .04:
            return
        self._last = now
        self.setLabelText(message)
        # A visible modal QProgressDialog processes pending Qt events here.
        self.setValue(value)
        if self.wasCanceled():
            raise InterruptedError
