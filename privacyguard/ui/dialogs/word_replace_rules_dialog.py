# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Word 多字段替换规则对话框（会话级规则，可导入/导出）"""
import re

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QMessageBox, QStyledItemDelegate, QComboBox,
)
from PyQt6.QtCore import Qt

from privacyguard.utils.helpers_word_rules import (
    normalize_word_replace_rules,
)
from privacyguard.ui.mixins.template_actions_mixin import TemplateActionsMixin

from privacyguard.ui.sky_icons import icon
from .dialog_chrome import heading, divider, notice, rules_table

WORD_RULE_SCHEMA_VERSION = 2


class _ModeEditor(QStyledItemDelegate):
    """界面显示中文，规则表、导入导出与校验仍使用原模式标识。"""
    labels = {"exact": "精确", "regex": "正则"}

    def displayText(self, value, locale):
        return self.labels.get(value, str(value))

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        rect = option.rect
        icon("down", "#546986").paint(painter, rect.right() - 24, rect.center().y() - 7, 14, 14)

    def createEditor(self, parent, option, index):
        combo = QComboBox(parent)
        for name, label in self.labels.items():
            combo.addItem(label, name)
        combo.activated.connect(lambda: self.commitData.emit(combo))
        return combo

    def setEditorData(self, editor, index):
        editor.setCurrentIndex(editor.findData(index.data()))

    def setModelData(self, editor, model, index):
        if editor.currentIndex() >= 0:
            model.setData(index, editor.currentData())


class WordReplaceRulesDialog(TemplateActionsMixin, QDialog):
    """Word 多字段替换规则对话框（会话级规则，可导入/导出）。"""

    def __init__(self, parent=None, rules=None, default_replacement_text="[已脱敏]",
                 title="替换规则设置", apply_text="应用规则", file_paths=None):
        super().__init__(parent)
        from privacyguard.ui.office_style import apply_office_style
        apply_office_style(self)
        self.setWindowTitle(title)
        from privacyguard.ui.office_style import fit_dialog
        fit_dialog(self, 856, 658)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)

        self.rules = normalize_word_replace_rules(rules or [], default_replacement_text)
        self.default_replacement_text = default_replacement_text if isinstance(default_replacement_text, str) and default_replacement_text else "[已脱敏]"

        main_layout = QVBoxLayout(self)

        main_layout.setContentsMargins(24, 17, 24, 17)
        main_layout.setSpacing(12)
        heading(main_layout, "list", title)
        tools = QHBoxLayout()
        header = QLabel("替换规则")
        header.setStyleSheet("font-size:15px; font-weight:700;")
        tools.addWidget(header)
        tools.addStretch()
        for text, slot in (("导入JSON", self.import_template), ("导出JSON", self.export_template)):
            button = QPushButton(text)
            button.setStyleSheet("QPushButton { background:transparent; border:none; color:#1A51CE; }"
                                 "QPushButton:hover, QPushButton:focus { background:#E8F0FF; }")
            button.clicked.connect(slot)
            tools.addWidget(button)
        main_layout.addLayout(tools)
        self.setup_template_controls(main_layout, file_paths)

        default_row = QHBoxLayout()
        default_row.addWidget(QLabel("默认替换文本:"))
        self.input_default_text = QLineEdit(self.default_replacement_text)
        self.input_default_text.setPlaceholderText("[已脱敏]")
        default_row.addWidget(self.input_default_text)
        main_layout.addLayout(default_row)

        self.table = QTableWidget(0, 4)
        rules_table(self.table)
        self.table.setItemDelegateForColumn(1, _ModeEditor(self.table))
        self.table.setHorizontalHeaderLabels(["启用", "模式", "查找文本", "替换文本"])
        self.table.horizontalHeaderItem(1).setToolTip("双击选择精确（exact）或正则（regex）")
        self.table.setColumnWidth(1, 100)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        main_layout.addWidget(self.table)

        self._actions(main_layout)
        hint = QLabel("支持精确(exact)和正则(regex)两种模式。执行顺序：精确优先，其次正则；同模式按规则顺序。")
        notice(hint, warning=True)
        main_layout.addWidget(hint)
        divider(main_layout)

        footer = QHBoxLayout()
        footer.addStretch()
        btn_cancel = QPushButton("取消")
        btn_apply = QPushButton(icon("check", "#FFFFFF"), apply_text)
        btn_cancel.setMinimumSize(84, 37)
        btn_apply.setMinimumHeight(37)
        btn_apply.setProperty("pgRole", "primary")
        footer.addWidget(btn_cancel)
        footer.addWidget(btn_apply)
        main_layout.addLayout(footer)

        btn_cancel.clicked.connect(self.reject)
        btn_apply.clicked.connect(self.apply_rules)

        for rule in self.rules:
            self.add_rule_row(rule)

        if self.table.rowCount() == 0:
            self.add_rule_row()

    def _actions(self, layout):
        row = QHBoxLayout()
        for glyph, title, slot in (
            ("plus", "新增规则", self.add_rule_row),
            ("trash", "删除规则", self.remove_selected_rule),
            ("arrowUp", "上移", lambda: self.move_selected_rule(-1)),
            ("arrowDown", "下移", lambda: self.move_selected_rule(1)),
        ):
            button = QPushButton(icon(glyph, "#AC3031" if glyph == "trash" else "#244BB8"), title)
            if glyph == "trash":
                button.setProperty("pgRole", "danger")
            button.clicked.connect(slot)
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)

    def add_rule_row(self, rule=None):
        rule = rule or {"enabled": True, "mode": "exact", "find": "", "replace": ""}
        row = self.table.rowCount()
        self.table.insertRow(row)

        enabled_item = QTableWidgetItem()
        enabled_item.setFlags(
            Qt.ItemFlag.ItemIsEnabled |
            Qt.ItemFlag.ItemIsUserCheckable |
            Qt.ItemFlag.ItemIsSelectable
        )
        enabled_item.setCheckState(Qt.CheckState.Checked if rule.get("enabled", True) else Qt.CheckState.Unchecked)
        self.table.setItem(row, 0, enabled_item)

        mode = str(rule.get("mode", "exact")).strip().lower()
        if mode not in ("exact", "regex"):
            mode = "exact"
        self.table.setItem(row, 1, QTableWidgetItem(mode))
        self.table.setItem(row, 2, QTableWidgetItem(str(rule.get("find", ""))))
        self.table.setItem(row, 3, QTableWidgetItem(str(rule.get("replace", ""))))
        self.table.selectRow(row)

    def remove_selected_rule(self):
        row = self.table.currentRow()
        if row < 0:
            return
        self.table.removeRow(row)
        if self.table.rowCount() == 0:
            self.add_rule_row()

    def move_selected_rule(self, direction):
        current_row = self.table.currentRow()
        if current_row < 0:
            return
        target_row = current_row + direction
        if target_row < 0 or target_row >= self.table.rowCount():
            return

        current_data = []
        target_data = []
        for col in range(self.table.columnCount()):
            current_item = self.table.item(current_row, col)
            target_item = self.table.item(target_row, col)
            current_data.append(current_item.clone() if current_item else QTableWidgetItem())
            target_data.append(target_item.clone() if target_item else QTableWidgetItem())

        for col in range(self.table.columnCount()):
            self.table.setItem(current_row, col, target_data[col])
            self.table.setItem(target_row, col, current_data[col])

        self.table.selectRow(target_row)

    def _collect_rules_from_table(self, validate_regex=True):
        errors = []
        rules = []
        default_text = self.input_default_text.text().strip() or "[已脱敏]"
        if self.table.rowCount() > 200 or len(default_text) > 2048:
            return [], default_text, ["最多 200 条规则，替换文字最多 2048 字。"]

        for row in range(self.table.rowCount()):
            enabled_item = self.table.item(row, 0)
            mode_item = self.table.item(row, 1)
            find_item = self.table.item(row, 2)
            replace_item = self.table.item(row, 3)

            enabled = enabled_item is not None and enabled_item.checkState() == Qt.CheckState.Checked
            mode = mode_item.text().strip().lower() if mode_item else "exact"
            find_text = find_item.text().strip() if find_item else ""
            replace_text = replace_item.text() if replace_item else ""
            if len(find_text) > 2048 or len(replace_text) > 2048:
                errors.append(f"第 {row+1} 行文字过长（上限 2048 字）")
                continue

            if mode not in ("exact", "regex"):
                errors.append(f"第 {row + 1} 行模式无效：{mode}（仅支持 exact/regex）")
                continue
            if enabled and not find_text:
                errors.append(f"第 {row + 1} 行查找文本不能为空")
                continue
            if enabled and mode == "regex" and validate_regex:
                try:
                    re.compile(find_text)
                except (re.error, RecursionError, OverflowError) as e:
                    errors.append(f"第 {row + 1} 行正则无效：{e}")
                    continue
            if not replace_text:
                replace_text = default_text

            rules.append({
                "enabled": enabled,
                "mode": mode,
                "find": find_text,
                "replace": replace_text
            })

        normalized = normalize_word_replace_rules(rules, default_text)
        return normalized, default_text, errors

    def apply_rules(self):
        rules, default_text, errors = self._collect_rules_from_table(validate_regex=True)
        if errors:
            QMessageBox.warning(self, "规则校验失败", "\n".join(errors))
            return

        rules = self.prepare_template_result(rules)
        if rules is None:
            return
        self.rules = rules
        self.default_replacement_text = default_text
        self.accept()

    def import_rules_json(self):
        return self.import_template()

    def export_rules_json(self):
        return self.export_template()
