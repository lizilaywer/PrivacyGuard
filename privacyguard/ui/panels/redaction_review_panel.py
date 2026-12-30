# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Collapsible review UI; owns no document mutations or original text."""
from PyQt6.QtCore import pyqtSignal, Qt
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QGridLayout, QLabel, QComboBox,
                             QTreeWidget, QTreeWidgetItem, QHeaderView, QPushButton)


class RedactionReviewPanel(QWidget):
    locate = pyqtSignal(object)
    decide = pyqtSignal(object, str)
    inspect_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        from privacyguard.ui.office_style import apply_office_style
        apply_office_style(self)
        self.setMinimumWidth(280)
        layout = QVBoxLayout(self)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.wrap_button = QPushButton("预览跨行位置")
        self.wrap_button.hide()
        layout.addWidget(self.wrap_button)
        self.direction_button = QPushButton("查看识别方向")
        self.direction_button.hide()
        self.direction_button.setToolTip("逐页核对方向和橙框，可选择是否旋转导出的页面。")
        layout.addWidget(self.direction_button)
        self.watermark_button = QPushButton("本页抗水印补查")
        self.watermark_button.hide()
        layout.addWidget(self.watermark_button)
        self.inspect_button = QPushButton("本页小字、二维码等补查")
        self.inspect_button.setProperty("pgRole", "emphasis")
        self.inspect_button.setToolTip("补查本页小字、二维码及文字层中的银行账号和发票号码。选中候选并点确认才添加遮罩。")
        self.inspect_button.clicked.connect(self.inspect_requested)
        layout.addWidget(self.inspect_button)
        self.filter = QComboBox()
        self.filter.addItems(["全部来源", "自动识别", "手工标记", "已排除", "待确认（跨行、补读、印章及签字）", "图片框核对"])
        self.filter.currentIndexChanged.connect(self._filter)
        layout.addWidget(self.filter)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["位置 / 类型", "状态"])
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.currentItemChanged.connect(self._update_actions)
        self.tree.itemClicked.connect(lambda item, _col: self._locate_click(item, False))
        self.tree.itemDoubleClicked.connect(lambda item, _col: self._locate_click(item, True))
        layout.addWidget(self.tree)
        self.detail = QLabel()
        self.detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail.setToolTip("原页局部放大，橙框表示待核对范围。关闭复核栏即清除。")
        self.detail.hide()
        self.tree.currentItemChanged.connect(self.clear_preview)
        layout.addWidget(self.detail)
        row = QGridLayout()
        self.action_buttons = {}
        for index, (text, action) in enumerate((("定位", "locate"), ("确认", "confirmed"), ("排除此处", "excluded"), ("恢复遮罩", "restore"))):
            button = QPushButton(text)
            if action == "confirmed":
                button.setProperty("pgRole", "primary")
            button.clicked.connect(lambda _checked=False, act=action: self._action(act))
            row.addWidget(button, index//2, index%2)
            self.action_buttons[action] = button
        layout.addLayout(row)
        note = QLabel("单击待确认项查看原文和橙框，确认后才遮罩。其他项目双击定位。Ctrl+Z 可撤销。")
        note.setWordWrap(True)
        layout.addWidget(note)

    def clear_preview(self, *_):
        self.preview_key = None
        self.detail.clear()
        self.detail.hide()

    def hideEvent(self, event):
        self.clear_preview()
        super().hideEvent(event)

    def preview_parts(self, page, parts, turn=0, *, key=None, ink=False):
        self.clear_preview()
        from privacyguard.ui.review_preview import review_preview
        try:
            preview = review_preview(page, parts, self.width()-36, turn=turn, require_all=bool(key), ink=ink)
        except (TypeError, ValueError, RuntimeError, MemoryError, ZeroDivisionError):
            return
        if preview is not None:
            self.preview_key = key
            self.detail.setPixmap(preview)
            self.detail.show()

    def _locate_click(self, item, double):
        row = item.data(0, Qt.ItemDataRole.UserRole)
        if bool(row.get("source") == "_pending" or row.get("check_bounds")) != double:
            self.locate.emit(row)

    def set_rows(self, rows, status):
        selected = self.tree.currentItem()
        old = selected.data(0, Qt.ItemDataRole.UserRole) if selected else None
        self.clear_preview()
        self.tree.clear()
        self.status.setText(status)
        for entry in rows:
            item = QTreeWidgetItem([entry["label"], {"pending": "待复核", "confirmed": "已确认", "excluded": "已排除", "checked": "已扫描", "unchecked": "未扫描", "stale": "已失效"}.get(entry["state"], "待复核")])
            item.setData(0, Qt.ItemDataRole.UserRole, entry)
            confidence = entry.get("confidence")
            reason = entry.get("reason")
            if reason:
                tooltip = reason + "。请定位后复核。"
            elif isinstance(confidence, (int, float)):
                tooltip = f"识别置信度：{confidence:.2f}（仍需人工复核）"
            else:
                tooltip = "该来源未提供可靠置信度，请定位后复核。"
            item.setToolTip(0, entry["label"] + "\n" + tooltip)
            self.tree.addTopLevelItem(item)
            if old and all(entry.get(key) == old.get(key) for key in ("page", "key", "source", "geometry", "choice_key", "match_key")):
                self.tree.setCurrentItem(item)
        if self.filter.currentIndex() == 4 and not any(r["source"] == "_pending" for r in rows):
            self.filter.setCurrentIndex(0)
        if self.filter.currentIndex() == 5 and not any(r.get("check_bounds") for r in rows):
            self.filter.setCurrentIndex(0)
        self.tree.resizeColumnToContents(1)
        self._filter()
        self._update_actions()

    def _update_actions(self, *_args):
        if not hasattr(self, "action_buttons"):
            return
        item = self.tree.currentItem()
        row = item.data(0, Qt.ItemDataRole.UserRole) if item else {}
        if not self.tree.isEnabled():
            for button in self.action_buttons.values():
                button.setEnabled(False)
            return
        source, state = row.get("source"), row.get("state")
        self.action_buttons["locate"].setEnabled(bool(row))
        self.action_buttons["confirmed"].setEnabled(source in ("ocr", "candidate", "_pending") and state == "pending")
        self.action_buttons["excluded"].setEnabled(source in ("ocr", "candidate", "_pending") and state != "excluded")
        self.action_buttons["restore"].setText("恢复到待确认" if row.get("needs_preview") and state == "excluded"
                                               else "恢复遮罩")
        self.action_buttons["restore"].setEnabled(source == "ocr" and state == "excluded")

    def _filter(self):
        mode = self.filter.currentIndex()
        for index in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(index)
            row = item.data(0, Qt.ItemDataRole.UserRole)
            show = (mode == 0 or mode == 1 and row["source"] in ("ocr", "candidate", "rule", "_pending") or
                    mode == 2 and row["source"] == "manual" or mode == 3 and row["state"] == "excluded" or
                    mode == 4 and row["source"] == "_pending" or mode == 5 and row.get("check_bounds"))
            item.setHidden(not bool(show))
            if not show and self.tree.currentItem() == item:
                self.tree.setCurrentItem(None)

    def _action(self, action):
        item = self.tree.currentItem()
        if item:
            row = item.data(0, Qt.ItemDataRole.UserRole)
            if action == "locate":
                self.locate.emit(row)
            else:
                self.decide.emit(row, action)
