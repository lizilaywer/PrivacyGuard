# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""打赏二维码对话框"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QSizePolicy, QLabel, QPushButton,
)
from PyQt6.QtCore import Qt

from theme import Theme
from .home_qr import HomeQrButton


class DonateDialog(QDialog):
    """打赏二维码对话框"""
    def __init__(self, parent=None):
        super().__init__(parent)
        from privacyguard.ui.office_style import apply_office_style
        apply_office_style(self)
        self.setWindowTitle("打赏支持")
        from privacyguard.ui.office_style import fit_dialog
        fit_dialog(self, 360, 440)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)

        # 获取当前主题
        self.theme = Theme.LIGHT if not parent or not hasattr(parent, 'is_dark') or not parent.is_dark else Theme.DARK

        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(24, 24, 24, 24)

        # 感谢文字
        thanks_label = QLabel("感谢您的支持！")
        thanks_label.setStyleSheet(f"""
            font-size: 18px;
            font-weight: bold;
            color: {self.theme['text']};
        """)
        thanks_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(thanks_label)

        subtitle = QLabel("您的支持是我持续更新的动力 ❤️")
        subtitle.setStyleSheet(f"font-size: 13px; color: {self.theme['text_secondary']};")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(subtitle)

        # 与首页共用已校验的打赏码。屏幕较小时可点击放大，不缩放整张海报。
        code = HomeQrButton("donate", self)
        code.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        if code.isEnabled():
            layout.addWidget(code, 1)
        else:
            layout.addWidget(QLabel("二维码加载失败"), alignment=Qt.AlignmentFlag.AlignCenter)

        # 提示文字
        tip_label = QLabel("微信扫码打赏")
        tip_label.setStyleSheet(f"font-size: 13px; color: {self.theme['text_secondary']};")
        tip_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(tip_label)

        # 关闭按钮
        close_btn = QPushButton("关闭")
        close_btn.setProperty("pgRole", "primary")
        close_btn.setDefault(True)
        close_btn.clicked.connect(self.accept)
        close_btn.setMinimumSize(112, 36)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignCenter)
