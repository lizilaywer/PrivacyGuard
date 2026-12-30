# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""图片排序对话框 - 支持拖拽调整图片顺序"""
import os

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QAbstractItemView, QListView, QStyledItemDelegate, QStyleOptionViewItem,
)
from PyQt6.QtGui import QPixmap, QIcon, QImageReader
from PyQt6.QtCore import Qt, QSize, QModelIndex

from privacyguard.ui.sky_icons import icon
from .dialog_chrome import heading, notice, divider


class _Thumbnail(QStyledItemDelegate):
    """保留线性模型的拖动换序，按实际顺序而非文件名生成页码。"""

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.decorationPosition = QStyleOptionViewItem.Position.Top
        option.decorationAlignment = Qt.AlignmentFlag.AlignCenter
        option.displayAlignment = Qt.AlignmentFlag.AlignCenter
        option.text = f"{index.row() + 1}   {option.text}"
        option.textElideMode = Qt.TextElideMode.ElideMiddle



class ImageListDialog(QDialog):
    """图片排序对话框 - 支持拖拽调整图片顺序"""
    def __init__(self, image_paths, parent=None, config=None):
        super().__init__(parent)

        # v37.4.1: 修复 Windows 深色模式下对话框显示问题
        self.setWindowFlags(
            Qt.WindowType.Dialog |
            Qt.WindowType.WindowTitleHint |
            Qt.WindowType.WindowCloseButtonHint
        )

        self.setWindowTitle("调整图片顺序")
        # v37.0: 从配置读取窗口尺寸
        if config:
            dialog_width = config.get("app.window.dialog_image_list_width", 600)
            dialog_height = config.get("app.window.dialog_image_list_height", 500)
        else:
            dialog_width, dialog_height = 600, 500
        from privacyguard.ui.office_style import fit_dialog
        if (dialog_width, dialog_height) == (600, 500):
            dialog_width, dialog_height = 818, 580
        fit_dialog(self, dialog_width, dialog_height)
        self.image_paths = image_paths

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(13)
        heading(layout, "img", self.windowTitle())

        # 说明标签
        info_label = QLabel("拖拽缩略图调整图片顺序，完成后点击「确认合并」")
        info_label.setWordWrap(True)
        layout.addWidget(info_label)

        # 缩略图列表（支持拖拽）
        self.list_widget = QListWidget()
        self.list_widget.setItemDelegate(_Thumbnail(self.list_widget))
        self.list_widget.setFlow(QListView.Flow.LeftToRight)
        self.list_widget.setWrapping(True)
        self.list_widget.setResizeMode(QListView.ResizeMode.Adjust)
        self.list_widget.setSpacing(5)
        self.list_widget.setIconSize(QSize(119, 151))
        self.list_widget.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list_widget.setDragDropOverwriteMode(False)
        self.list_widget.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list_widget.setSelectionMode(QListWidget.SelectionMode.SingleSelection)

        # 添加缩略图
        for path in image_paths:
            item = QListWidgetItem(os.path.basename(path))
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
            item.setSizeHint(QSize(175, 209))
            # 生成缩略图
            try:
                reader = QImageReader(os.fspath(path))
                bounds = reader.size()
                if bounds.isValid():
                    target = self.list_widget.iconSize() * min(2.0, self.devicePixelRatioF())
                    reader.setScaledSize(bounds.scaled(target, Qt.AspectRatioMode.KeepAspectRatio))
                pixmap = QPixmap.fromImage(reader.read())
                thumb = QIcon(pixmap)
                thumb.addPixmap(pixmap, QIcon.Mode.Selected)
                item.setIcon(thumb)
            except (OSError, IOError, ValueError) as e:
                # 安全审计 v40.1: 不打印路径，改 logger
                import logging as _lg
                _lg.getLogger(__name__).warning("[ImageMergeDialog] 缩略图生成失败: %s", type(e).__name__)
                pass
            self.list_widget.addItem(item)

        layout.addWidget(self.list_widget, 1)
        self._add_sort_controls(layout)
        hint = QLabel("合并后自动进入 PDF 脱敏工作台，检查页序后再导出文件。")
        notice(hint)
        layout.addWidget(hint)
        divider(layout)

        # 按钮
        btn_layout = QHBoxLayout()
        btn_ok = QPushButton(icon("layers", "#FFFFFF"), "确认合并")
        btn_ok.setProperty("pgRole", "primary")
        btn_ok.setMinimumSize(121, 37)
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self.accept)
        btn_cancel = QPushButton("取消")
        btn_cancel.setMinimumSize(85, 37)
        btn_cancel.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_ok)
        layout.addLayout(btn_layout)

        # v37.4.1: 应用对话框主题样式
        self._apply_dialog_theme()

    def _add_sort_controls(self, layout):
        row = QHBoxLayout()
        row.addStretch()
        self._earlier = QPushButton(icon("left"), "向前移")
        self._later = QPushButton(icon("right"), "向后移")
        for button, delta in ((self._earlier, -1), (self._later, 1)):
            button.setAutoDefault(False)
            button.clicked.connect(lambda checked=False, step=delta: self._move(step))
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)
        self.list_widget.currentRowChanged.connect(self._actions)
        self.list_widget.model().rowsMoved.connect(self._actions)
        self.list_widget.setCurrentRow(0)
        self._actions()

    def _actions(self):
        row = self.list_widget.currentRow()
        self._earlier.setEnabled(row > 0)
        self._later.setEnabled(0 <= row < self.list_widget.count() - 1)

    def _move(self, delta):
        source = self.list_widget.currentRow()
        destination = source + delta
        if source < 0 or not 0 <= destination < self.list_widget.count():
            return
        model = self.list_widget.model()
        if model.moveRow(QModelIndex(), source, QModelIndex(), destination + (delta > 0)):
            self.list_widget.setCurrentRow(destination)
            self.list_widget.scrollToItem(self.list_widget.item(destination))
            self._actions()

    def _apply_dialog_theme(self):
        """应用对话框浅色主题样式（v37.4.1: 修复 Windows 深色模式显示问题）"""
        from privacyguard.ui.office_style import office_rules
        self.setStyleSheet(office_rules() + """
            QListWidget { border:none; }
            QListWidget::item { padding:6px; border:1px solid #D9E3F1; border-radius:9px; }
            QListWidget::item:hover { background:#F4F8FF; }
            QListWidget::item:selected { background:#F2F6FF; border:2px solid #265DE1; color:#194FCE; }
        """)

    def get_ordered_paths(self):
        """获取排序后的图片路径"""
        paths = []
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            paths.append(item.data(Qt.ItemDataRole.UserRole))
        return paths
