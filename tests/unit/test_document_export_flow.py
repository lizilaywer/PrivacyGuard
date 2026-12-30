# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""保存时的工作版本、口令、书签和取消清理须一致。"""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import fitz
from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QColor

from privacyguard.ui import document_export as ui
from privacyguard.utils.document_source import SourceRevision
from privacyguard.utils.export_transaction import ExportValidationError
from privacyguard.utils.helpers_pdf import effective_pdf_export_masks
from privacyguard.utils.pdf_export import PdfExportPlan


class SaveFlow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src, self.out = (Path(tmp.name) / name for name in ("input.pdf", "output.pdf"))
        with fitz.open() as doc:
            doc.new_page(width=220, height=130).insert_text((30, 52), "SAMPLE")
            doc.set_toc([[1, "BEFORE", 1]])
            doc.save(self.src)
        doc = fitz.open(self.src)
        self.addCleanup(doc.close)
        self.toc = [[1, "APPROVED", 1]]
        self.window = SimpleNamespace(
            doc=doc, _source_revision=SourceRevision.capture(self.src), _pdf_modified=False,
            _pdf_auth_password="", pdf_open_password="", pdf_edit_password="",
            current_color=QColor(0, 0, 0), page_data={0: {"manual": [QRectF(22, 31, 72, 31)]}},
            toc_edited=True, bookmark_panel=SimpleNamespace(collect_toc=lambda: self.toc),
            _refresh_undo_redo_buttons=Mock(), review_dock=Mock(), refresh_review=Mock(),
            _ensure_edit_permission=Mock(return_value=True), _ocr_processed_pages={0},
        )

    def plan(self, policy="preserve"):
        return PdfExportPlan.capture(self.window, effective_pdf_export_masks(self.window.page_data), policy)

    def test_choices_do_not_follow_later_widget_changes(self):
        self.window.pdf_open_password = "sample-password"
        plan = self.plan()
        self.assertNotIn("sample-password", repr(plan))
        self.window.pdf_open_password = ""
        self.window.page_data[0]["manual"].clear()
        self.toc[0][1] = "CHANGED"
        self.window.current_color = QColor(255, 255, 255)
        self.assertIsNotNone(plan.write(self.out))
        with fitz.open(self.out) as saved:
            self.assertTrue(saved.needs_pass)
            self.assertGreater(saved.authenticate("sample-password"), 0)
            self.assertEqual(saved.get_toc(), [[1, "APPROVED", 1]])
            self.assertNotIn("SAMPLE", saved[0].get_text())
            self.assertEqual(saved[0].get_pixmap().pixel(44, 44), (0, 0, 0))
        self.assertEqual(self.window.doc.get_toc()[0][1], "BEFORE")
        self.assertIn("SAMPLE", self.window.doc[0].get_text())

    def test_modified_working_copy_and_deleted_bookmarks(self):
        self.window._pdf_modified = True
        self.window.doc[0].insert_text((30, 97), "ADDED")
        self.toc.clear()
        self.plan().write(self.out)
        with fitz.open(self.out) as saved:
            self.assertEqual(saved.get_toc(), [])
            self.assertIn("ADDED", saved[0].get_text())
        with fitz.open(self.src) as original:
            self.assertNotIn("ADDED", original[0].get_text())

    def test_bookmark_failure_stops_before_publication_without_titles(self):
        self.out.write_bytes(b"existing")
        with patch("privacyguard.utils.pdf_export.apply_bookmarks", side_effect=ValueError("SENSITIVE")):
            with self.assertRaises(ExportValidationError) as ctx:
                self.plan().write(self.out)
        self.assertNotIn("SENSITIVE", str(ctx.exception))
        self.assertEqual(self.out.read_bytes(), b"existing")
        self.assertFalse(self.window.doc.is_closed)

    def test_error_or_return_closes_all_copies_keeps_original(self):
        for policy in ("raster", "preserve", "sanitize"):
            for error in (None, ValueError("sample")):
                with self.subTest(policy=policy, error=error):
                    with patch("privacyguard.utils.pdf_export.save_verified_pdf", return_value=None,
                               side_effect=error) as save:
                        if error:
                            with self.assertRaises(ValueError):
                                self.plan(policy).write(self.out)
                        else:
                            self.assertIsNone(self.plan(policy).write(self.out))
                    self.assertTrue(save.call_args.args[0].is_closed)
                    self.assertFalse(self.window.doc.is_closed)
                    self.assertFalse(self.out.exists())

    def test_replacement_during_file_picker_does_not_use_new_document(self):
        def picker(*args):
            self.window._source_revision = SourceRevision.capture(self.src)
            return str(self.out), ""
        with patch.object(ui.QFileDialog, "getSaveFileName", side_effect=picker):
            ui.save_document(self.window)
        self.window._ensure_edit_permission.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_failure_releases_busy_flag_progress_and_cursor(self):
        with patch.object(ui, "QApplication") as app, patch.object(ui, "QMessageBox") as msg, \
                patch.object(ui.QFileDialog, "getSaveFileName", return_value=(str(self.out), "")), \
                patch("privacyguard.ui.dialogs.pdf_export_options_dialog.choose_pdf_export_policy",
                      return_value=("preserve", "")), \
                patch("privacyguard.ui.dialogs.pdf_export_progress.PdfExportProgress") as progress, \
                patch.object(ui, "finish_draft") as finish, \
                patch.object(PdfExportPlan, "write", side_effect=ExportValidationError("test")):
            ui.save_document(self.window)
        self.assertFalse(self.window._pdf_export_running)
        msg.critical.assert_called_once()
        app.setOverrideCursor.assert_called_once()
        app.restoreOverrideCursor.assert_called_once()
        progress.return_value.deleteLater.assert_called_once()
        finish.assert_not_called()
        self.window.refresh_review.assert_called_once()

    def test_return_during_word_coverage_does_not_touch_drafts_or_double_restore_cursor(self):
        w = self.window
        w.file_path = str(self.src)
        w.word_data, w.word_replace_rules, w.custom_keyword_rules, w.replacement_text = {}, [], [], ""
        with patch.object(ui, "QApplication") as app, patch("docx.Document"), \
                patch("privacyguard.utils.word_parts.apply_word_data", return_value={}), \
                patch("privacyguard.ui.dialogs.word_coverage_dialog.confirm_word_coverage", return_value=False):
            ui.save_word(w, str(self.out))
        app.setOverrideCursor.assert_called_once()
        app.restoreOverrideCursor.assert_called_once()
        self.assertFalse(self.out.exists())
