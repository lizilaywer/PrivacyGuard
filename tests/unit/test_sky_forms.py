# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""清风蓝分类设置、手动画布预览与导出权限边界。"""

import unittest
from unittest.mock import patch

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialog, QWidget

from privacyguard.ui.dialogs import pdf_export_options_dialog as output
from privacyguard.ui.dialogs.manual_region_dialog import ManualRegionRedactDialog
from privacyguard.ui.dialogs.settings_dialog import SettingsDialog
from privacyguard.ui.widgets import SinglePageCanvas


class SkyFormsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["pg-sky-forms"])

    def show_hidden(self, widget):
        widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        widget.show()
        self.app.processEvents()
        self.addCleanup(widget.deleteLater)
        self.addCleanup(widget.close)
        return widget

    def test_settings_category_reflow_keeps_all_rules_and_edits(self):
        rules = {f"类型{i}": f"pattern{i}" for i in range(17)}
        settings = self.show_hidden(SettingsDialog(default_rules=rules, doc_context="pdf"))
        settings._select_all_rules()
        for width, columns in ((870, 3), (640, 2), (510, 1), (870, 3)):
            settings.resize(width, 480)
            self.app.processEvents()
            self.assertEqual(settings.rules_grid.count(), 17)
            self.assertEqual(settings.rules_grid.itemAtPosition(1, 0).widget(), settings.checks[f"类型{columns}"])
        for i, section in enumerate(settings._settings_sections):
            settings.settings_nav.setCurrentRow(i)
            self.app.processEvents()
            self.assertEqual([p for p in settings._settings_sections if p.isVisible()], [section])
            self.assertEqual(settings.content_scroll.verticalScrollBar().value(), 0)
        settings.settings_nav.setCurrentRow(1)
        settings.txt_custom_rules.setPlainText("2025年|2026")
        settings.cb_bookmark_redact.setChecked(True)
        settings.settings_nav.setCurrentRow(0)
        settings.btn_settings_save.click()
        self.assertEqual(settings.selected_rules, list(rules.values()))
        self.assertEqual(settings.custom_keyword_rules[0]["find"], "2025年")
        self.assertEqual(settings.custom_keyword_rules[0]["replace"], "2026")
        self.assertTrue(settings.bookmark_redact_enabled)

    def test_settings_preserve_explicit_empty_rules_ocr_percent_and_inactive_keywords(self):
        class MemoryConfig(dict):
            def set(self, key, value, persist=False):
                self[key] = value

            def save(self):
                return True

        defaults = {"身份证号": "id", "手机号码": "phone", "日期时间": "date"}
        first = self.show_hidden(SettingsDialog(default_rules=defaults))
        first.save_settings()
        self.assertEqual(first.selected_rules, ["id", "phone"])
        rules = [
            {"enabled": False, "find": "停用", "replace": "无"},
            {"enabled": True, "find": "2025年", "replace": "2026"},
        ]
        for value in (-29, 29):
            config = MemoryConfig({"ocr.box_adjust_ratio": value / 100, "ocr.box_adjust_range": [-.29, .29]})
            dialog = self.show_hidden(SettingsDialog(
                config_manager=config, current_rules=[], default_rules=defaults, custom_keyword_rules=rules))
            self.assertEqual(dialog.slider_adjust.value(), value)
            self.assertEqual(dialog.txt_custom_rules.toPlainText(), "2025年|2026")
            dialog.cb_bookmark_redact.setChecked(True)
            dialog.save_settings()
            self.assertEqual(dialog.selected_rules, [])
            self.assertEqual(config["ui.scan_preferences"]["rule_names"], [])
            self.assertEqual(config["ocr.box_adjust_ratio"], value / 100)
            self.assertEqual(config["redaction.custom_keyword_rules"], rules)
            self.assertEqual(config["redaction.custom_keywords"], "2025年")

    def test_explicit_clear_also_empties_disabled_only_keywords(self):
        dialog = self.show_hidden(SettingsDialog(
            custom_keyword_rules=[{"enabled": False, "find": "停用", "replace": ""}]))
        dialog._clear_custom_keywords()
        dialog.save_settings()
        self.assertEqual(dialog.custom_keyword_rules, [])
        self.assertEqual(dialog.custom_keywords, "")

    def test_preview_only_uses_matching_rendered_canvas_including_masks(self):
        host = QWidget()
        canvas = host.canvas_left = SinglePageCanvas(3)
        image = QPixmap(350, 110)
        image.fill(Qt.GlobalColor.white)
        rect = QRectF(100, 30, 80, 40)
        canvas.update_content(image, 1, [], [rect])
        self.show_hidden(canvas)
        dialog = self.show_hidden(ManualRegionRedactDialog(recognized_text="2025年"))
        dialog.set_region_preview(host, 0, rect)
        self.assertTrue(dialog.preview.isHidden())
        for turn in (0, 90, 180, 270):
            dialog.set_region_preview(host, 3, rect, turn)
            self.assertFalse(dialog.preview.isHidden())
            clipped = dialog.preview.pixmap().toImage()
            self.assertLess(clipped.pixelColor(clipped.rect().center()).lightness(), 100)
        dialog.cb_search_all.setChecked(True)
        dialog.input_replace.setText("<b>2026</b>")
        self.assertEqual(dialog.after.textFormat(), Qt.TextFormat.PlainText)
        self.assertEqual(dialog.replacement_text, "<b>2026</b>")
        dialog.btn_pure_mask.click()
        self.assertTrue(dialog.preview.pixmap().isNull())
        self.assertFalse(dialog.search_whole_doc)
        self.assertEqual(dialog.replacement_text, "")

    def test_policy_card_edge_click_and_forced_raster(self):
        for reason in ("", "请使用纯图"):
            dialog = self.show_hidden(output.PdfExportOptionsDialog({"forms": 1}, require_image=reason))
            for choice in (2, 0, 1):
                card = dialog.group.button(choice)
                pos = card.rect().bottomRight() - card.rect().center() / 8
                QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=pos)
                self.assertEqual(dialog.group.checkedId(), 2 if reason else choice)

    def test_changed_encryption_requires_confirmation_and_unchanged_source(self):
        parent = QWidget()
        parent.pdf_open_password, parent.pdf_edit_password = "old", "restricted"
        parent._source_revision = object()
        parent.doc = object()
        parent._refresh_encrypt_button_state = lambda: None
        for accepted, confirmed, changed in ((False, True, False), (True, False, False),
                                             (True, True, True), (True, True, False)):
            def choose(dialog):
                dialog.pending_passwords = ("", "")
                if changed:
                    parent._source_revision = object()
                return QDialog.DialogCode.Accepted if accepted else QDialog.DialogCode.Rejected

            with patch.object(output, "inventory_pdf", return_value={"forms": 0, "alternate": 0, "metadata": 1}), \
                    patch.object(output.PdfExportOptionsDialog, "exec", choose), \
                    patch.object(output, "confirm_output_permissions", return_value=confirmed) as ask:
                policy, _ = output.choose_pdf_export_policy(parent, parent.doc)
                self.assertEqual(ask.called, accepted)
                ok = accepted and confirmed and not changed
                self.assertEqual(policy, "preserve" if ok else None)
                self.assertEqual(parent.pdf_open_password, "" if ok else "old")
                self.assertEqual(parent.pdf_edit_password, "" if ok else "restricted")
