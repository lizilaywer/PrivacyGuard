# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""On-demand direction review. Only keep the current, bounded preview."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QPixmap, QTransform
from PyQt6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QMessageBox,
                             QPushButton, QSizePolicy, QVBoxLayout)

from privacyguard.ui.office_style import apply_office_style


from privacyguard.ui.sky_icons import icon
from .dialog_chrome import heading, divider, notice


class DirectionReviewDialog(QDialog):
    """Previewing and turning do not edit anything. Return explicit choices only."""

    def __init__(self, parent, pages, render):
        super().__init__(parent)
        self.setWindowTitle("查看识别方向")
        apply_office_style(self)
        from privacyguard.ui.office_style import fit_dialog
        fit_dialog(self, 690, 630)
        self.pages = pages
        self.render = render
        self.changes = {}
        self.locate = None
        self._image = QPixmap()
        self.turn = 0
        self._bulk = {n: -d["turn"] for n, d in pages.items()
                      if d["whole"] and not d["review"] and d["turn"]}
        self.order = sorted(pages, key=lambda n: (not pages[n]["review"], n))

        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(20, 15, 20, 15)
        heading(layout, "reset", self.windowTitle(), dense=True)
        top = QHBoxLayout()
        self.previous = QPushButton(icon("left"), "上一页")
        self.next = QPushButton(icon("right"), "下一页")
        self.page_list = QComboBox()
        for n in self.order:
            state = "请核对" if pages[n]["review"] else "已校正识别方向"
            self.page_list.addItem(f"第 {n+1} 页  ·  {state}")
        top.addWidget(self.previous)
        top.addWidget(self.page_list, 1)
        top.addWidget(self.next)
        layout.addLayout(top)
        self.explanation = QLabel()
        notice(self.explanation)
        layout.addWidget(self.explanation)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(240, 100)
        self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.preview.setStyleSheet("background:#eaf0f7;border-radius:10px;")
        layout.addWidget(self.preview, 1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        controls = QHBoxLayout()
        self.left = QPushButton(icon("undo"), "左转 90°")
        self.right = QPushButton(icon("redo"), "右转 90°")
        self.original = QPushButton(icon("reset"), "原方向")
        self.jump = QPushButton(icon("target"), "到原页核对")
        self.jump.setProperty("pgRole", "emphasis")
        for button in (self.left, self.right, self.original):
            controls.addWidget(button)
        controls.addStretch()
        controls.addWidget(self.jump)
        layout.addLayout(controls)
        divider(layout)
        actions = QHBoxLayout()
        self.rotate_all = QPushButton(f"按建议转正 {len(self._bulk)} 页…")
        self.rotate_all.setVisible(len(self._bulk) > 1)
        self.rotate_one = QPushButton(icon("check", "#FFFFFF"), "按预览旋转本页")
        self.rotate_one.setProperty("pgRole", "primary")
        close = QPushButton("关闭")
        actions.addWidget(self.rotate_all)
        actions.addStretch()
        actions.addWidget(self.rotate_one)
        actions.addWidget(close)
        layout.addLayout(actions)

        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        close.setDefault(True)
        close.clicked.connect(self.reject)
        self.previous.clicked.connect(lambda: self.page_list.setCurrentIndex(self.page_list.currentIndex()-1))
        self.next.clicked.connect(lambda: self.page_list.setCurrentIndex(self.page_list.currentIndex()+1))
        self.page_list.currentIndexChanged.connect(self._load)
        self.left.clicked.connect(lambda: self._show(self.turn+90))
        self.right.clicked.connect(lambda: self._show(self.turn-90))
        self.original.clicked.connect(lambda: self._show(0))
        self.rotate_one.clicked.connect(self._apply_one)
        self.rotate_all.clicked.connect(self._apply_all)
        self.jump.clicked.connect(self._jump)
        self._load(0)

    def _load(self, i):
        self.number = self.order[i]
        info = self.pages[self.number]
        self.previous.setEnabled(i > 0)
        self.next.setEnabled(i+1 < len(self.order))
        self.explanation.setText("这里显示原文。绿框已加遮罩，橙框待确认。左右转只预览，关闭不改原页。")
        self.preview.clear()
        self._image = QPixmap()
        try:
            self._image = self.render(self.number)
        except (TypeError, ValueError, RuntimeError, MemoryError, OverflowError):
            pass
        if self._image.isNull():
            self.preview.setText("预览不可用，请到原页核对。")
            self.rotate_all.setEnabled(False)
        self._show(info["turn"] if info["whole"] else 0)

    def _show(self, turn):
        self.turn = turn % 360
        available = not self._image.isNull()
        self.rotate_one.setEnabled(bool(self.turn) and available)
        self.original.setEnabled(bool(self.turn))
        label = {0: "原方向", 90: "左转 90°", 180: "旋转 180°", 270: "右转 90°"}[self.turn]
        info = self.pages[self.number]
        note = ("文字较少或方向不一致，请核对文字和框的位置。" if info["review"] else
                "只校正了局部图片的识别方向。" if not info["whole"] else "导出默认沿用原页方向。")
        self.status.setText(f"当前预览为{label}。{note}")
        self._fit()

    def _fit(self):
        if not self._image.isNull():
            pix = self._image.transformed(QTransform().rotate(-self.turn))
            # Account for desktop scaling without allocating display-sized
            # bitmaps on a maximised high-DPI window.
            ratio = self.preview.devicePixelRatioF()
            extent = self.preview.size()
            limit = 1600 / max(1, extent.width(), extent.height())
            factor = min(ratio, limit)
            scaled = pix.scaled(extent * factor, Qt.AspectRatioMode.KeepAspectRatio,
                                Qt.TransformationMode.SmoothTransformation)
            scaled.setDevicePixelRatio(factor)
            self.preview.setPixmap(scaled)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "preview"):
            self._fit()

    def _apply_one(self):
        if self.turn and not self._image.isNull():
            self.changes = {self.number: -self.turn}
            self.accept()

    def _apply_all(self):
        if QMessageBox.question(
            self, "批量转正页面",
            f"按自动建议旋转 {len(self._bulk)} 页，已有遮罩会跟随页面。"
            "不包括方向存疑或仅含局部校正的页面。手动预览角度不会用于批量操作。\n"
            f"修改在导出后生效，可用 {QKeySequence(QKeySequence.StandardKey.Undo).toString(QKeySequence.SequenceFormat.NativeText)} 撤销。是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) == QMessageBox.StandardButton.Yes:
            self.changes = dict(self._bulk)
            self.accept()

    def _jump(self):
        self.locate = self.number
        self.accept()
