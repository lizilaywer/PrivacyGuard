# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Preview and native-dialog regressions, with synthetic text and images only."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication, QComboBox, QStyleOptionViewItem

from privacyguard.ui.dialogs.feedback_dialog import FeedbackDialog
from privacyguard.ui.dialogs.home_qr import HomeQrButton
from privacyguard.ui.dialogs.image_list_dialog import ImageListDialog
from privacyguard.ui.dialogs.word_replace_rules_dialog import WordReplaceRulesDialog
from privacyguard.ui.word_presentation import add_rule_markers
from privacyguard.utils.helpers_word_preview import word_match_resolver
from privacyguard.utils.word_layout import panel_marks


class WordPresentationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["word-presentation-test"])

    def test_rule_overlay_preserves_original_manual_target_and_avoids_replacement_content(self):
        entry = {"text": "甲乙丙丁戊己", "manual": [{"start": 1, "end": 3}]}
        rules = [dict(enabled=True, mode="exact", find="甲乙丙丁", replace="<b>示例</b>")]
        before = word_match_resolver([], "某", [])(entry)
        after = word_match_resolver(rules, "某", [])(entry)
        left = {"p": panel_marks(before)}
        right = {"p": panel_marks(after, replaced=True)}
        add_rule_markers(left, right)
        self.assertEqual([(m["start"], m["end"], m["source"]) for m in left["p"]],
                         [(0, 1, "rule"), (1, 3, "manual"), (3, 4, "rule")])
        self.assertEqual(left["p"][1]["manual_start"], 1)
        self.assertEqual(left["p"][1]["manual_end"], 3)
        self.assertTrue(all("replacement" not in m for m in left["p"]))
        self.assertEqual(right["p"][0]["replacement"], "<b>示例</b>")

    def test_mode_change_and_reorder_keep_template_values(self):
        rules = [dict(enabled=True, mode="exact", find=str(i), replace="样本") for i in range(2)]
        dlg = WordReplaceRulesDialog(rules=rules)
        self.addCleanup(dlg.deleteLater)
        table = dlg.table
        index = table.model().index(1, 1)
        editor = table.itemDelegateForColumn(1)
        combo = editor.createEditor(table, QStyleOptionViewItem(), index)
        self.assertIsInstance(combo, QComboBox)
        editor.setEditorData(combo, index)
        self.assertEqual(combo.currentData(), "exact")
        combo.setCurrentIndex(combo.findData("regex"))
        editor.setModelData(combo, table.model(), index)
        dlg.move_selected_rule(-1)
        values, _, errors = dlg._collect_rules_from_table()
        self.assertFalse(errors)
        self.assertEqual([(r["find"], r["mode"]) for r in values], [("1", "regex"), ("0", "exact")])

    def test_feedback_uses_the_same_code_controls_and_reopens_after_closing(self):
        dialog = FeedbackDialog()
        self.addCleanup(dialog.deleteLater)
        kinds = []

        def close_modal():
            active = self.app.activeModalWidget()
            if active is not None:
                kinds.extend(button._kind for button in active.findChildren(HomeQrButton))
                active.reject()

        for open_dialog in (dialog._show_wx_qrcode, dialog._show_donate) * 2:
            QTimer.singleShot(0, close_modal)
            open_dialog()
        self.assertEqual(kinds, ["wx", "donate", "wx", "donate"])

    def test_sort_keeps_full_paths_for_same_named_images_and_focus(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for i in range(3):
                path = Path(tmp) / str(i) / "test.png"
                path.parent.mkdir()
                image = QImage(80, 50, QImage.Format.Format_RGB32)
                image.fill(Qt.GlobalColor.white)
                self.assertTrue(image.save(str(path)))
                paths.append(str(path))
            dlg = ImageListDialog(paths)
            self.addCleanup(dlg.deleteLater)
            self.assertFalse(dlg._earlier.isEnabled())
            self.assertFalse(dlg.list_widget.item(0).icon().isNull())
            dlg._later.click()
            dlg._later.click()
            self.assertFalse(dlg._later.isEnabled())
            self.assertEqual(dlg.get_ordered_paths(), [paths[1], paths[2], paths[0]])
            dlg._earlier.click()
            self.assertEqual(dlg.get_ordered_paths(), [paths[1], paths[0], paths[2]])
            self.assertEqual(dlg.list_widget.currentRow(), 1)
