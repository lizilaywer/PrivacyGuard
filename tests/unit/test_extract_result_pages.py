# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Exercise the real extraction canvas, floating panel and PDF result offscreen."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fitz
from PyQt6.QtCore import QEvent, QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog, QMainWindow, QMenu, QMessageBox, QWidget

from privacyguard.ui.mixins.extract_mixin import ExtractMixin
from privacyguard.ui.panels.extract_side_panel import ExtractSidePanel
from privacyguard.ui.pdf_preview import render_page
from privacyguard.ui.widgets import SinglePageCanvas
from privacyguard.utils.document_source import SourceRevision


class _Desk(ExtractMixin, QMainWindow):
    def __init__(self, document):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.setCentralWidget(QWidget())
        self.resize(1050, 735)
        self.doc = document
        self.page_data = {}
        self.pdf_open_password = self.pdf_edit_password = ""
        self.manual_replace_prompt = True
        self.zoom_level = 1.0
        self.canvas_left = SinglePageCanvas(0, self.centralWidget())
        self.canvas_right = SinglePageCanvas(1, self.centralWidget())
        self.canvas_left.setGeometry(0, 0, 250, 400)
        self.canvas_right.setGeometry(260, 0, 400, 700)
        self.canvas_left.setPixmap(render_page(document[0], self.zoom_level, self.canvas_left))
        self.extract_side_panel = p = ExtractSidePanel(self)
        p.hide()
        p.new_page_clicked.connect(self._start_new_result_page)
        p.export_clicked.connect(self._finish_extract)
        p.delete_clicked.connect(self._delete_selected_segment)
        p.move_up_clicked.connect(lambda: self._move_selected_segment(-1))
        p.move_down_clicked.connect(lambda: self._move_selected_segment(1))
        p.replace_clicked.connect(self._replace_selected_segment)
        p.prev_page_clicked.connect(lambda: self._change_view_page(-1))
        p.next_page_clicked.connect(lambda: self._change_view_page(1))

    @staticmethod
    def _safe_canvas_update(canvas, *args):
        canvas.update_content(*args)

    @staticmethod
    def _ensure_edit_permission(for_copy):
        return for_copy

    def _set_info_bar_message(self, text):
        self.message = text


class TestExtractResultPages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["extract-result-tests"])

    def setUp(self):
        self.doc = fitz.open()
        for name, width in (("ALPHA", 250), ("BETA", 300), ("GAMMA", 180)):
            page = self.doc.new_page(width=width, height=400)
            page.insert_text((20, 55), name)
            page.insert_text((20, 350), "OUTSIDE")
        self.w = _Desk(self.doc)
        self.p = self.w.extract_side_panel
        self.w.show()
        self.w.enter_extract_mode()
        self.app.processEvents()

    def tearDown(self):
        if self.w._extract_active:
            self.w.exit_extract_mode()
        self.w.close()
        self.w.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.doc.close()

    def take(self, source):
        self.w.canvas_left.vertical_region_selected.emit(source, 0.0, 100.0)

    def pick(self, y):
        QTest.mouseClick(self.w.canvas_right, Qt.MouseButton.LeftButton, pos=QPoint(200, y))

    def test_new_page_is_visible_navigable_and_not_exported_until_used(self):
        self.take(0)
        self.p.btn_new_page.click()
        self.assertEqual(self.w._extract_view_page, 1)
        self.assertEqual(len(self.w._extract_result_doc), 1)
        self.assertTrue(self.p.btn_prev_page.isEnabled())
        self.assertFalse(self.p.btn_next_page.isEnabled())
        size = self.w.canvas_right.pixmap().deviceIndependentSize()
        self.assertAlmostEqual(size.width(), 250, delta=1)
        self.assertAlmostEqual(size.height(), 400, delta=1)
        self.pick(55)
        self.assertEqual(self.w._extract_selected, -1)
        self.p.btn_prev_page.click()
        self.assertTrue(self.p.btn_next_page.isEnabled())
        self.assertEqual(self.w._extract_view_page, 0)
        self.assertIn("追加到结果页 2", self.w.message)
        self.take(1)
        self.assertEqual(self.w._extract_view_page, 1)
        self.assertIn("BETA", self.w._extract_result_doc[1].get_text())

    def test_delete_first_page_then_new_page_has_consistent_numbers_and_export(self):
        self.take(0)
        self.p.btn_new_page.click()
        self.take(1)
        self.p.btn_prev_page.click()
        self.pick(55)
        self.p.btn_delete.click()
        self.p.btn_new_page.click()
        self.take(2)
        self.assertIn("拼接到结果页 2", self.w.message)
        self.assertEqual(self.w._extract_view_page, 1)
        self.assertEqual([len(s) for s in self.w._extract_segments], [1, 1])
        self.p.btn_new_page.click()
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / "source.pdf"
            dest = src.with_name("result.pdf")
            self.doc.save(src)
            self.w.file_path = str(src)
            self.w._source_revision = SourceRevision.capture(src)
            with (patch.object(QFileDialog, "getSaveFileName", return_value=(str(dest), "")),
                  patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Ok),
                  patch.object(QMessageBox, "information"),
                  patch.object(QMessageBox, "warning") as warning,
                  patch.object(QMessageBox, "clickedButton",
                               lambda box: next(b for b in box.buttons() if b.text() == "导出报告"))):
                self.p.btn_export.click()
                warning.assert_not_called()
            self.w._source_revision.verify()
            with fitz.open(dest) as result:
                self.assertEqual([p.get_text().strip() for p in result], ["BETA", "GAMMA"])
            report = dest.with_name("result_提取报告.txt").read_text(encoding="utf-8")
            self.assertIn("共 2 页，2 个片段", report)
            self.assertNotIn("结果页 3", report)
            self.assertTrue(self.w._extract_saved)

    def test_append_while_reading_first_page_keeps_first_page_intact(self):
        self.take(0)
        self.p.btn_new_page.click()
        self.take(1)
        self.p.btn_prev_page.click()
        self.take(2)
        self.assertEqual(self.w._extract_view_page, 1)
        result = self.w._extract_result_doc
        self.assertEqual(result[0].get_text().strip(), "ALPHA")
        self.assertEqual(result[1].get_text().split(), ["BETA", "GAMMA"])

    def test_remove_middle_page_then_replace_without_changing_later_target(self):
        for page in range(3):
            self.take(page)
            self.p.btn_new_page.click()
        for _ in range(2):
            self.p.btn_prev_page.click()
        self.pick(55)
        self.p.btn_delete.click()
        self.assertEqual(self.w._extract_view_page, 1)
        self.assertEqual(self.p.page_label.text(), "2/3")
        self.assertEqual(self.p.target_label.text(), "追加 3")
        self.pick(55)
        self.p.btn_replace.click()
        self.p.btn_next_page.click()
        self.assertFalse(self.p.btn_new_page.isEnabled())
        self.assertFalse(self.p.btn_delete.isEnabled())
        self.take(1)
        self.assertEqual(self.w._extract_view_page, 1)
        self.assertEqual(self.w._extract_selected, 1)
        self.take(2)
        self.assertEqual(self.w._extract_view_page, 2)
        self.assertEqual([p.get_text().strip() for p in self.w._extract_result_doc], ["ALPHA", "BETA", "GAMMA"])

    def test_new_page_is_idempotent_and_does_not_dirty_saved_content(self):
        self.take(0)
        pdf = self.w._extract_result_doc
        self.w._extract_saved = True
        for _ in range(3):
            self.p.btn_new_page.click()
            self.p.btn_prev_page.click()
        self.assertEqual(len(self.w._extract_segments), 2)
        self.assertEqual(len(pdf), 1)
        self.assertIs(self.w._extract_result_doc, pdf)
        self.assertTrue(self.w._extract_saved)
        self.pick(30)
        self.p.btn_delete.click()
        self.assertEqual(self.w._extract_segments, [[]])
        self.assertEqual(len(self.w._extract_result_doc), 0)
        self.assertFalse(self.p.btn_prev_page.isEnabled())
        self.assertFalse(self.p.btn_next_page.isEnabled())
        self.take(2)
        self.assertIn("拼接到结果页 1", self.w.message)

    def test_rebuild_failure_cannot_publish_or_remove_partial_changes(self):
        self.take(0)
        self.w._extract_saved = True
        pdf = self.w._extract_result_doc
        with (patch("privacyguard.ui.mixins.extract_mixin.build_result_doc_from_segments",
                    side_effect=ValueError("synthetic failure")),
              patch.object(QMessageBox, "warning") as warning):
            self.p.btn_delete.click()
            self.take(1)
            self.p.btn_replace.click()
            self.take(2)
            self.assertEqual(warning.call_count, 3)
        self.assertEqual(self.w._extract_replace_target, (0, 0))
        self.assertTrue(self.w._extract_saved)
        self.assertIs(self.w._extract_result_doc, pdf)
        self.assertEqual(pdf[0].get_text().strip(), "ALPHA")
        self.p.btn_replace.click()
        self.take(1)
        self.assertEqual(self.w._extract_result_doc[0].get_text().split(), ["ALPHA", "BETA"])
        self.assertTrue(pdf.is_closed)

    def test_repeated_replace_and_exit_have_no_dangling_actions(self):
        for _ in range(2):
            self.take(0)
            self.p.btn_replace.click()
            self.p.btn_replace.click()
            self.take(1)
            self.p.btn_replace.click()
            self.take(2)
            self.assertEqual(self.w._extract_result_doc[0].get_text().split(), ["ALPHA", "GAMMA"])
            self.p.btn_replace.click()
            self.w.exit_extract_mode()
            self.assertTrue(self.w.canvas_left.manual_replace_prompt)
            self.assertFalse(self.w.canvas_right.interaction_disabled)
            self.assertFalse(self.p.isVisible())
            self.assertFalse(self.p._cancel.isEnabled())
            self.w.enter_extract_mode()
            self.assertIsNone(self.w._extract_replace_target)

    def test_fractional_zoom_mixed_width_hit_bands_and_actions(self):
        self.take(2)
        self.take(1)
        for zoom in (0.5, 1.25, 1.75, 2.5):
            self.w.zoom_level = zoom
            self.w._refresh_extract_preview()
            size = self.w.canvas_right.pixmap().deviceIndependentSize()
            self.assertAlmostEqual(size.width(), 300 * zoom, delta=1)
            self.assertAlmostEqual(size.height(), 200 * zoom, delta=1)
            self.pick(int(100 * zoom) - 1)
            self.assertEqual(self.w._extract_selected, 0)
            self.assertFalse(self.p.btn_move_up.isEnabled())
            self.pick(int(100 * zoom))
            self.assertEqual(self.w._extract_selected, 1)
            self.assertFalse(self.p.btn_move_down.isEnabled())
            with patch.object(QMenu, "exec") as menu:
                self.w._on_extract_context_menu(QPoint(200, int(200 * zoom) + 1))
                menu.assert_not_called()
        self.p.btn_move_up.click()
        self.assertEqual(self.w._extract_result_doc[0].get_text().split(), ["BETA", "GAMMA"])
        self.p.btn_move_down.click()
        self.assertEqual(self.w._extract_result_doc[0].get_text().split(), ["GAMMA", "BETA"])

    def test_clipped_range_and_invalid_selection_never_poison_next_result(self):
        self.w._on_extract_region_selected(0, -200, 100)
        self.w._on_extract_region_selected(1, 500, 512)
        self.w._on_extract_region_selected(2, 1, float("nan"))
        self.w._on_extract_region_selected(2, 0, 0.8)
        self.w._on_extract_region_selected(2, 0, 1)
        self.assertEqual(self.w._extract_result_doc[0].rect.height, 101)
        self.assertEqual(self.w._extract_segments[0][0]["y_min"], 0)
        self.assertEqual(self.w._extract_bands[-1], (1, 100, 101))

    def test_panel_controls_stay_accessible_after_resize_and_hide_show(self):
        for width, height in ((1270, 860), (800, 600), (780, 430), (620, 330), (1024, 670)):
            self.w.resize(width, height)
            self.app.processEvents()
            parent = self.w.centralWidget()
            self.assertTrue(parent.rect().contains(self.p.geometry()))
            self.assertEqual(len(self.p._buttons), 8)
            for i, btn in enumerate(self.p._buttons):
                self.assertTrue(btn.text() and btn.accessibleName())
                self.assertTrue(self.p.rect().contains(btn.geometry()))
                if i:
                    self.assertLess(self.p._buttons[i-1].geometry().bottom(), btn.y())
            self.w.hide()
            self.w.show()

    def test_extracting_original_has_default_no_when_masks_or_password_exist(self):
        self.take(0)
        for reason in ("password", "mask"):
            self.w.pdf_open_password = "synthetic" if reason == "password" else ""
            self.w.page_data = {0: {"manual": [1]}} if reason == "mask" else {}
            with (patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as q,
                  patch.object(QFileDialog, "getSaveFileName") as choose):
                self.p.btn_export.click()
                self.assertEqual(q.call_args.args[-1], QMessageBox.StandardButton.No)
                choose.assert_not_called()
                self.assertFalse(self.w._extract_saved)

    def test_source_page_removed_before_report_keeps_existing_destination(self):
        self.take(2)
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / "source.pdf"
            dest = src.with_name("keep.pdf")
            self.doc.save(src)
            self.w.file_path = str(src)
            self.w._source_revision = SourceRevision.capture(src)
            dest.write_bytes(b"preserve")
            self.doc.delete_page(2)
            with (patch.object(QFileDialog, "getSaveFileName", return_value=(str(dest), "")),
                  patch.object(QMessageBox, "warning") as warning,
                  patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Ok)):
                self.w._finish_extract()
                warning.assert_called_once()
            self.assertEqual(dest.read_bytes(), b"preserve")
            self.assertFalse(self.w._extract_saved)
            self.w._source_revision.verify()

    def test_dock_follows_the_viewport_instead_of_covering_toolbar(self):
        self.w.exit_extract_mode()
        stage = QWidget(self.w.centralWidget())
        stage.show()
        self.w.scroll = stage
        self.w.enter_extract_mode()
        for top, left, width, height in ((175, 0, 800, 404), (175, 300, 680, 340), (115, 0, 1024, 615)):
            stage.setGeometry(left, top, width, height)
            self.app.processEvents()
            self.assertTrue(stage.geometry().contains(self.p.geometry()))
            self.assertEqual(len(self.p._buttons), 8)
