# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Collapsible review UI; owns no document mutations or original text."""
from PyQt6.QtCore import pyqtSignal, QSize, Qt
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QScrollArea, QSizePolicy, QToolButton,
                             QWidget, QVBoxLayout, QGridLayout, QLabel, QComboBox,
                             QTreeWidget, QTreeWidgetItem, QHeaderView, QPushButton)


from privacyguard.ui.sky_icons import icon
from theme import Theme

from .review_list import ReviewDelegate, ReviewImage, colors, parts, state_label


def _style():
    t = Theme.LIGHT
    return f"""
        #reviewBody, #reviewScroll, #reviewList {{border: none; background: {t['surface']};}}
        #reviewBody QLabel {{background: transparent; color: {t['secondary']}; font-size: 12px; border: none;}}
        #reviewBody QPushButton {{min-width: 0; font-size: 12px; min-height: 28px; padding: 1px 5px;}}
        #reviewBody QComboBox {{padding: 3px 5px; min-height: 23px;}}
        #reviewBody QTreeWidget::item {{border: none; padding: 0;}}
        #reviewBody QFrame#reviewTabs {{background: {t['background']}; border: none; border-radius: 9px;}}
        #reviewTabs QToolButton {{
            font-size: 12px; border: 1px solid transparent; background: transparent;
            color: {t['secondary']}; padding: 0; border-radius: 7px;
        }}
        #reviewTabs QToolButton:hover {{background: {t['hover']};}}
        #reviewTabs QToolButton:checked {{
            background: {t['surface']}; color: {t['primary']}; border-color: {t['border']}; font-weight: 600;
        }}
        #reviewTabs QToolButton:focus {{border-color: {t['primary']};}}
        #reviewBody QFrame#reviewCard {{background: {t['info_bar']}; border: 1px solid {t['outline']}; border-radius: 12px;}}
        #reviewBody QLabel#cardHeading {{font-size: 14px; font-weight: 600; color: {t['text']};}}
        #reviewBody QLabel#reviewOriginal {{
            background: {t['surface']}; border: 1px solid {t['soft_border']}; border-radius: 7px; padding: 5px;
        }}
        #reviewBody #nextPending {{color: {t['primary']}; border: none; background: transparent;}}
        #reviewBody #nextPending:focus, #reviewBody #nextPending:hover {{background: {t['hover']};}}
    """


class RedactionReviewPanel(QWidget):
    locate = pyqtSignal(object)
    decide = pyqtSignal(object, str)
    inspect_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        from privacyguard.ui.office_style import apply_office_style
        apply_office_style(self)
        self.setMinimumWidth(282)
        self.setStyleSheet(self.styleSheet() + _style())
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("reviewScroll")
        self.scroll.setWidgetResizable(True)
        outer.addWidget(self.scroll)
        self.body = QWidget()
        self.body.setObjectName("reviewBody")
        self.scroll.setWidget(self.body)
        layout = QVBoxLayout(self.body)
        layout.setContentsMargins(16, 4, 16, 12)
        layout.setSpacing(8)
        self._tabs(layout)
        self.filter = QComboBox()
        self.filter.addItems(["全部来源", "自动识别", "手工标记", "已排除", "待确认（跨行、补读、印章及签字）", "图片框核对", "已确认"])
        self.filter.setAccessibleName("筛选来源或图片框")
        self.filter.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.filter.currentIndexChanged.connect(self._filter)
        self.filter.hide()
        layout.addWidget(self.filter)
        self._card(layout)
        self._tree(layout)
        self._checks(layout)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self._filter()
        self._update_actions()

    def sizeHint(self):
        return QSize(360, 470)

    def _tabs(self, layout):
        tabs = QFrame()
        tabs.setObjectName("reviewTabs")
        line = QHBoxLayout(tabs)
        line.setContentsMargins(3, 3, 3, 3)
        line.setSpacing(1)
        self.tabs = {}
        for mode, name in ((0, "全部"), (4, "待确认"), (6, "已确认"), (3, "已排除")):
            button = QToolButton()
            button.setText(name)
            button.setCheckable(True)
            button.setAccessibleName(name)
            button.setFixedHeight(31)
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _, m=mode: self._tab(m))
            self.tabs[mode] = button
            line.addWidget(button, 1)
        layout.addWidget(tabs)

    def toggle_filter(self):
        if self.filter.isHidden():
            self.filter.show()
            self.filter.setFocus()
        else:
            self.filter.setCurrentIndex(0)
            self.filter.hide()

    def _tab(self, mode):
        self.filter.hide()
        if mode != self.filter.currentIndex():
            self.filter.setCurrentIndex(mode)
        else:
            self.tabs[mode].setChecked(True)

    def _checks(self, layout):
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

    def _tree(self, layout):
        line = QHBoxLayout()
        self.num = QLabel()
        self.next_pending = QPushButton("下一处待确认")
        self.next_pending.setObjectName("nextPending")
        self.next_pending.setIcon(icon("arrow", Theme.LIGHT["primary"]))
        self.next_pending.clicked.connect(self._next)
        line.addWidget(self.num, 1)
        line.addWidget(self.next_pending)
        layout.addLayout(line)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["位置 / 类型", "状态"])
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setObjectName("reviewList")
        self.tree.setHeaderHidden(True)
        self.tree.setColumnHidden(1, True)
        self.tree.setMouseTracking(True)
        self.tree.setAccessibleName("复核清单")
        self.tree.setItemDelegate(ReviewDelegate(self.tree))
        self.tree.setMinimumHeight(110)
        self.tree.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.tree.currentItemChanged.connect(self.clear_preview)
        self.tree.itemClicked.connect(lambda item, _col: self._locate_click(item, False))
        self.tree.itemDoubleClicked.connect(lambda item, _col: self._locate_click(item, True))
        layout.addWidget(self.tree, 1)

    def _next(self):
        if not self.tree.isEnabled():
            return
        count = self.tree.topLevelItemCount()
        current = self.tree.indexOfTopLevelItem(self.tree.currentItem())
        for i in range(count):
            item = self.tree.topLevelItem((current + i + 1) % count)
            row = item.data(0, Qt.ItemDataRole.UserRole)
            if row.get("source") == "_pending":
                if item.isHidden():
                    self._tab(4)
                self.tree.setCurrentItem(item)
                self.tree.scrollToItem(item)
                self.locate.emit(row)
                return

    def _card(self, outer):
        self.card = QFrame()
        self.card.setObjectName("reviewCard")
        outer.addWidget(self.card)
        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(12, 11, 12, 11)
        layout.setSpacing(7)
        line = QHBoxLayout()
        self.symbol = QLabel()
        self.symbol.setFixedSize(34, 34)
        self.symbol.setAlignment(Qt.AlignmentFlag.AlignCenter)
        line.addWidget(self.symbol)
        text = QVBoxLayout()
        text.setSpacing(1)
        self.heading = QLabel()
        self.heading.setObjectName("cardHeading")
        self.subtitle = QLabel()
        for label in (self.heading, self.subtitle):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            text.addWidget(label)
        line.addLayout(text, 1)
        self.badge = QLabel()
        line.addWidget(self.badge)
        layout.addLayout(line)
        self.detail = ReviewImage()
        self.detail.setObjectName("reviewOriginal")
        self.detail.setMinimumHeight(94)
        self.detail.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail.setToolTip("原页局部放大，橙框表示待核对范围。关闭复核栏即清除。")
        self.detail.hide()
        layout.addWidget(self.detail)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        row = QGridLayout()
        self.action_buttons = {}
        for index, (text, action) in enumerate((("定位", "locate"), ("恢复遮罩", "restore"),
                                                ("排除此处", "excluded"), ("确认", "confirmed"))):
            button = QPushButton(text)
            if action == "confirmed":
                button.setProperty("pgRole", "primary")
                button.setIcon(icon("check", Theme.LIGHT["surface"]))
            button.clicked.connect(lambda _checked=False, act=action: self._action(act))
            row.addWidget(button, index//2, index%2)
            self.action_buttons[action] = button
        row.setColumnMinimumWidth(0, 84)
        row.setColumnStretch(1, 1)
        layout.addLayout(row)
        from PyQt6.QtGui import QKeySequence
        undo = QKeySequence(QKeySequence.StandardKey.Undo).toString(QKeySequence.SequenceFormat.NativeText)
        self.guide = QLabel(f"单击待确认项查看原文和橙框，确认后才遮罩。其他项目双击定位。{undo} 可撤销。")
        self.guide.setWordWrap(True)
        outer.addWidget(self.guide)

    def clear_preview(self, *_):
        self.preview_key = None
        self.detail.clear()
        self.detail.hide()
        self._update_actions()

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
            self._update_actions()
            self.scroll.verticalScrollBar().setValue(0)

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
            item = QTreeWidgetItem([entry["label"], state_label(entry)])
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
        self.counts = {0: len(rows), 4: sum(r["source"] == "_pending" for r in rows),
                       6: sum(r["state"] == "confirmed" for r in rows), 3: sum(r["state"] == "excluded" for r in rows)}
        self.next_pending.setVisible(bool(self.counts[4]))
        self._count_titles()
        self._filter()
        self._update_actions()

    def _update_actions(self, *_args):
        if not hasattr(self, "action_buttons"):
            return
        item = self.tree.currentItem()
        row = item.data(0, Qt.ItemDataRole.UserRole) if item else {}
        source, state = row.get("source"), row.get("state")
        self.card.setVisible(bool(row))
        self.guide.setVisible(not bool(row))
        if row:
            self._describe(row)
        eligible = source in ("ocr", "candidate", "_pending")
        self.action_buttons["confirmed"].setVisible(eligible and state == "pending")
        self.action_buttons["excluded"].setVisible(eligible and state != "excluded")
        self.action_buttons["restore"].setVisible(source == "ocr" and state == "excluded")
        self.action_buttons["locate"].setVisible(self.detail.isHidden() or not eligible or state != "pending")
        if not self.tree.isEnabled():
            for button in self.action_buttons.values():
                button.setEnabled(False)
            return
        self.action_buttons["locate"].setEnabled(bool(row))
        self.action_buttons["confirmed"].setEnabled(source in ("ocr", "candidate", "_pending") and state == "pending")
        self.action_buttons["excluded"].setEnabled(source in ("ocr", "candidate", "_pending") and state != "excluded")
        self.action_buttons["restore"].setText("恢复到待确认" if row.get("needs_preview") and state == "excluded"
                                               else "恢复遮罩")
        self.action_buttons["restore"].setEnabled(source == "ocr" and state == "excluded")

    def _describe(self, row):
        title, subtitle, symbol = parts(row)
        self.heading.setText(title)
        self.subtitle.setText(subtitle)
        self.badge.setText(state_label(row))
        bg, fg = colors(row)
        self.symbol.setPixmap(icon(symbol, fg).pixmap(18, 18))
        for label in (self.symbol, self.badge):
            label.setStyleSheet(f"QLabel {{background: {bg}; color: {fg}; padding: 4px 6px; border-radius: 6px;}}")
        pending = row.get("source") in ("_pending", "candidate")
        self.action_buttons["confirmed"].setText("确认遮罩" if pending else "确认")
        self.note.setText(("请先定位原图，核对橙框后再确认。" if self.detail.isHidden() else
                           "橙框仅标出候选范围，确认后才会遮罩。") if pending else "双击项目定位，请核对原文与范围。")

    def _count_titles(self):
        for mode, count in getattr(self, "counts", {}).items():
            button = self.tabs[mode]
            label = f"{button.accessibleName()} {count}"
            button.setToolTip(label)
            if button.fontMetrics().horizontalAdvance(label) + 7 > button.width():
                label = button.accessibleName()
            button.setText(label)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._count_titles()

    def _filter(self):
        mode = self.filter.currentIndex()
        for key, button in self.tabs.items():
            button.setChecked(key == mode)
        if mode not in self.tabs:
            self.filter.show()
        visible = 0
        for index in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(index)
            row = item.data(0, Qt.ItemDataRole.UserRole)
            show = (mode == 0 or mode == 1 and row["source"] in ("ocr", "candidate", "rule", "_pending") or
                    mode == 2 and row["source"] == "manual" or mode == 3 and row["state"] == "excluded" or
                    mode == 4 and row["source"] == "_pending" or mode == 5 and row.get("check_bounds") or
                    mode == 6 and row["state"] == "confirmed")
            visible += int(bool(show))
            item.setHidden(not bool(show))
            if not show and self.tree.currentItem() == item:
                self.tree.setCurrentItem(None)
        self.num.setText(f"复核清单    {visible} 项")

    def _action(self, action):
        item = self.tree.currentItem()
        if item:
            row = item.data(0, Qt.ItemDataRole.UserRole)
            if action == "locate":
                self.locate.emit(row)
            else:
                self.decide.emit(row, action)
