# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Explicit per-file selection, no filename heuristics or inherited state."""
import os
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QLabel, QTableWidget, QTableWidgetItem,
    QComboBox, QDialogButtonBox, QHeaderView, QPushButton)
from privacyguard.utils.rule_templates import canonical_file, preset_rules
from privacyguard.ui.sky_icons import icon
from .dialog_chrome import heading, divider, notice, rules_table


class BatchFilePlanDialog(QDialog):
    def __init__(self, files, common_rules, parent=None):
        super().__init__(parent)
        from privacyguard.ui.office_style import apply_office_style
        apply_office_style(self)
        self.files = list(files)
        self.common_rules = common_rules
        self.custom_rules = {}
        self.setWindowTitle("逐文件规则计划")
        from privacyguard.ui.office_style import fit_dialog
        fit_dialog(self, 810, 500)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(14)
        heading(layout, "sliders", self.windowTitle())
        note = QLabel("默认每个文件使用当前规则。可单独选择起始模板或跳过；未设置或全部停用的规则将跳过，不生成副本。图片仍需另行核对。")
        notice(note)
        layout.addWidget(note)
        self.table = QTableWidget(len(files), 3)
        self.table.setHorizontalHeaderLabels(["文件", "本文件规则", "调整"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        rules_table(self.table)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        for row, path in enumerate(files):
            item = QTableWidgetItem(os.path.basename(path))
            item.setIcon(icon("file", "#2059D5"))
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 0, item)
            combo = QComboBox()
            combo.addItems(["当前规则", "卷宗", "合同", "流水", "人事", "自定义", "跳过此文件"])
            combo.activated.connect(lambda _choice, index=row: self._choose_rules(index))
            item.setToolTip(path)
            self.table.setCellWidget(row, 1, combo)
            button = QPushButton(icon("sliders"), "调整规则")
            button.clicked.connect(lambda _checked=False, index=row: self.edit_row(index))
            self.table.setCellWidget(row, 2, button)
        layout.addWidget(self.table)
        divider(layout)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setProperty("pgRole", "primary")
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def plan(self):
        mapping = {}
        for row, path in enumerate(self.files):
            choice = self.table.cellWidget(row, 1).currentText()
            mapping[canonical_file(path)] = self.rules_for_row(row, choice)
        return mapping

    def rules_for_row(self, row, choice=None):
        choice = choice or self.table.cellWidget(row, 1).currentText()
        if choice == "跳过此文件":
            return None
        if choice == "当前规则":
            return self.common_rules
        if choice == "自定义":
            return self.custom_rules.get(row, [])
        return preset_rules(choice)

    def _choose_rules(self, row):
        combo = self.table.cellWidget(row, 1)
        if combo.currentText() == "自定义" and row not in self.custom_rules:
            self.edit_row(row)
            if row not in self.custom_rules:
                combo.setCurrentText("跳过此文件")

    def edit_row(self, row):
        from privacyguard.ui.dialogs.word_replace_rules_dialog import WordReplaceRulesDialog
        rules = self.rules_for_row(row)
        if self.table.cellWidget(row, 1).currentText() == "自定义" and row not in self.custom_rules:
            rules = self.common_rules
        editor = WordReplaceRulesDialog(self, rules=rules or [],
                                       title="本文件规则：" + os.path.basename(self.files[row]))
        if editor.exec() == QDialog.DialogCode.Accepted:
            self.custom_rules[row] = editor.rules
            self.table.cellWidget(row, 1).setCurrentText("自定义")
