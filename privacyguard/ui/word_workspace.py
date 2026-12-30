# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""清风蓝 Word 工作区。仅组装容器，文档加载与释放仍交给 word_preview_resources。"""

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtWidgets import QBoxLayout, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from privacyguard.ui.sky_icons import icon


def _layout(layout, gap=0):
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(gap)
    return layout


def _heading(title, badge, after):
    frame = QFrame()
    row = QHBoxLayout(frame)
    row.setContentsMargins(22, 0, 22, 0)
    row.setSpacing(9)
    dot = QFrame()
    dot.setFixedSize(8, 8)
    dot.setStyleSheet("border-radius:4px;background:" + ("#225CE5" if after else "#DC963F"))
    row.addWidget(dot)
    label = QLabel(title)
    label.setObjectName("wordCompareLabel")
    label.setStyleSheet("color:#172942;font-size:15px;font-weight:700;background:transparent")
    row.addWidget(label, 1)
    tag = QLabel(badge)
    tag.setStyleSheet("font-size:12px;font-weight:600;padding:3px 8px;border-radius:6px;" +
                      ("color:#174CC7;background:#E6EEFF" if after else
                       "color:#924C09;background:#FFF0D6"))
    row.addWidget(tag, 0, Qt.AlignmentFlag.AlignVCenter)
    return frame, label


def _columns(window):
    window.word_compare_header = QFrame()
    window.word_compare_header.setObjectName("wordCompareHeader")
    window.word_compare_header.setStyleSheet(
        "QFrame#wordCompareHeader {background:#FAFCFF;border-bottom:1px solid #DCE5F1;}"
    )
    row = window.word_header_layout = _layout(QHBoxLayout(window.word_compare_header))
    left, window.lbl_word_original_header = _heading("原文预览", "匹配原文", False)
    right, window.lbl_word_replaced_header = _heading("替换后预览", "替换结果", True)
    window.word_header_divider = QFrame()
    window.word_header_divider.setFixedWidth(1)
    window.word_header_divider.setStyleSheet("background:#DCE5F1")
    row.addWidget(left, 1)
    row.addWidget(window.word_header_divider)
    row.addWidget(right, 1)
    window.word_workspace_shell_layout.addWidget(window.word_compare_header)

    window.word_compare_content = QFrame()
    window.word_compare_content.setObjectName("wordCompareContent")
    window.word_compare_content.setStyleSheet("QFrame#wordCompareContent {background:#D2DEEB;}")
    row = window.word_compare_layout = _layout(QHBoxLayout(window.word_compare_content), gap=1)
    window.word_preview_original_panel = QWidget()
    window.word_preview_replaced_panel = QWidget()
    window.original_panel_layout = _layout(QVBoxLayout(window.word_preview_original_panel))
    window.replaced_panel_layout = _layout(QVBoxLayout(window.word_preview_replaced_panel))
    row.addWidget(window.word_preview_original_panel, 1)
    row.addWidget(window.word_preview_replaced_panel, 1)
    window.word_workspace_shell_layout.addWidget(window.word_compare_content, 1)


def _status(window):
    footer = window.word_footer = QFrame()
    footer.setObjectName("wordFooter")
    footer.setStyleSheet("""
        QFrame#wordFooter { background:white; border-top:1px solid #DCE5F1; }
        QLabel { font-size:13px; background:transparent; color:#516680; }
        QLabel#wordCount { color:#1C56D1; }
        QPushButton { padding:5px 9px; border:1px solid transparent; border-radius:6px;
            background:transparent; color:#1C56D1; font-size:13px; }
        QPushButton:hover { background:#E8F0FF; }
        QPushButton:focus { border-color:#2461E5; }
    """)
    row = QHBoxLayout(footer)
    row.setContentsMargins(21, 3, 15, 3)
    row.setSpacing(10)
    glyph = QLabel()
    glyph.setPixmap(icon("file", "#526884").pixmap(QSize(16, 16), footer.devicePixelRatioF()))
    row.addWidget(glyph)
    row.addWidget(QLabel("Word 文档"))
    line = QFrame()
    line.setFixedSize(1, 16)
    line.setStyleSheet("background:#DDE5F1;")
    row.addWidget(line)
    window.word_match_count = QLabel()
    window.word_match_count.setObjectName("wordCount")
    row.addWidget(window.word_match_count, 1)
    review = QPushButton(icon("review", "#1C56D1"), "复核识别结果")
    review.setCursor(Qt.CursorShape.PointingHandCursor)
    review.setAutoDefault(False)
    review.clicked.connect(window.btn_review.click)
    row.addWidget(review)
    window.word_workspace_shell_layout.addWidget(footer)


def _batch_actions(window):
    # 文件名和规则文字都只作为文本显示。统计和筛选独占一行，长提示不挤掉失败数。
    for label in (window.lbl_batch_current_file, window.lbl_batch_meta, window.lbl_batch_metric_rules_note):
        label.setTextFormat(Qt.TextFormat.PlainText)
    window.batch_result_header_layout.setDirection(QBoxLayout.Direction.TopToBottom)
    window.batch_result_header_layout.setStretch(0, 0)
    window.batch_result_header_layout.setStretch(1, 0)
    for name, glyph in (("edit_rules", "list"), ("pick_files", "file"),
                        ("retry_failed", "reset"), ("open_output", "folder")):
        getattr(window, "btn_batch_" + name).setIcon(icon(glyph, "#2455BC"))
    window.batch_result_table.verticalHeader().setDefaultSectionSize(44)
    window.batch_result_table.setStyleSheet("""
        QTableWidget#batchResultTable { selection-background-color:#E5EEFF;
            selection-color:#183461; border:1px solid #DDE5F1; border-radius:9px; }
        QTableWidget#batchResultTable::item { border-bottom:1px solid #E5ECF5; }
        QTableWidget#batchResultTable QHeaderView::section {
            color:#4D637E; background:#F4F7FB; border:0; padding:9px 7px; }
    """)


def build_word_workspace(window):
    """必须在工具栏和批量结果区之后构建。保留主窗的单双栏切换与同步接口。"""
    window.word_compare_container = QWidget()
    outer = window.word_compare_outer_layout = _layout(QVBoxLayout(window.word_compare_container))
    window.word_workspace_shell = QFrame()
    window.word_workspace_shell_layout = _layout(QVBoxLayout(window.word_workspace_shell))
    _columns(window)
    _status(window)
    row = window.word_workspace_row_layout = _layout(QHBoxLayout())
    row.addWidget(window.word_workspace_shell, 1)
    outer.addLayout(row, 1)
    _batch_actions(window)
    layout_word_workspace(window)


def layout_word_workspace(window):
    """纸张宽度由页面自身的媒体查询控制，避免窄窗与高倍缩放下叠加留白。"""
    if not hasattr(window, "word_footer"):
        return
    compact = window.height() < 760
    window.word_compare_header.setMinimumHeight(40 if compact else 48)
    window.word_footer.setMinimumHeight(38 if compact else 46)


def update_word_status(window, updates):
    if hasattr(window, "word_match_count"):
        count = sum(map(len, updates.values()))
        window.word_match_count.setText(f"预览匹配 {count} 处" if count else "可选中文字进行脱敏")


def update_batch_file(window, total_selected):
    """结束后不把空的当前任务显示为仍在等待。"""
    if window.batch_stage in ("finished", "stopped"):
        window.lbl_batch_current_file.setText("本轮处理已结束")
    elif window.batch_current_file:
        window.lbl_batch_current_file.setText(f"当前文件：{window.batch_current_file}")
    elif total_selected:
        window.lbl_batch_current_file.setText("当前文件：等待开始处理")
    else:
        window.lbl_batch_current_file.setText("当前文件：尚未选择批量文档")
