# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Small shared style for supplemental UI, matching the existing light app."""
from theme import Theme
import sys


def apply_office_style(widget):
    theme = Theme.LIGHT
    family = "'Microsoft YaHei UI', 'Microsoft YaHei', sans-serif" if sys.platform == "win32" else Theme.FONT_FAMILY
    widget.setStyleSheet(f"""
        QWidget {{ font-family: {family}; font-size: 12px; color: {theme['text']}; }}
        QDialog {{ background: {theme['surface']}; }}
        QPushButton {{ padding: 6px 10px; border: 1px solid {theme['border']}; border-radius: 6px; background: {theme['surface']}; }}
        QPushButton:hover {{ background: {theme['hover']}; }}
        QPushButton:disabled {{ color: {theme['text_secondary']}; }}
        QTreeWidget {{ background: {theme['surface']}; border: 1px solid {theme['border']}; border-radius: 6px; }}
        QComboBox {{ padding: 5px; }}
    """)
