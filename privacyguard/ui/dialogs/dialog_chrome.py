# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""轻量原生弹窗共用的标题、提示与表格。保留系统标题栏和键盘默认动作。"""

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel

from privacyguard.ui.sky_icons import icon


def heading(layout, name, title, *, dense=False, line=True):
    """沿用父窗的布局与焦点顺序，窄屏允许标题换行。"""
    row = QHBoxLayout()
    row.setSpacing(12)
    tile = QLabel()
    size = 32 if dense else 38
    tile.setFixedSize(size, size)
    tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
    tile.setStyleSheet("background:#EAF1FF; border:0; border-radius:10px;")
    tile.setPixmap(icon(name, "#2457DA").pixmap(QSize(21, 21), tile.devicePixelRatioF()))
    row.addWidget(tile)
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setText(title)
    label.setStyleSheet("color:#122D4E; font-size:19px; font-weight:700;")
    row.addWidget(label, 1)
    layout.addLayout(row)
    if line:
        divider(layout)
    return label


def divider(layout):
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet("background:#DBE5F1; border:none;")
    layout.addWidget(line)


def notice(label, warning=False):
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setStyleSheet("font-size:13px; border-radius:9px; padding:10px 13px;" +
                        ("background:#FFF3DF; color:#83450A;" if warning else
                         "background:#EAF2FF; color:#264C8D;"))


def rules_table(table):
    table.setShowGrid(False)
    table.verticalHeader().setDefaultSectionSize(46)
    table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    table.horizontalHeader().setMinimumHeight(39)
    table.setStyleSheet("""
        QTableWidget { color:#1D3653; background:white; border:1px solid #DCE6F3;
            border-radius:9px; selection-background-color:#E7EEFF; selection-color:#163357; }
        QTableWidget::item { border-bottom:1px solid #E3EBF4; padding:5px 9px; }
        QTableWidget::item:selected { background:#E7EEFF; color:#163357; }
        QHeaderView::section { color:#536A85; background:#F4F7FB;
            border:0; border-bottom:1px solid #DEE8F1; padding:7px 9px; }
        QLineEdit { padding:4px 6px; }
    """)
