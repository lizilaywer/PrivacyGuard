# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Opening, explicit permission, cancellation and export using a real Qt workbench."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fitz
from PyQt6.QtCore import QEvent, QRectF, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialog, QFileDialog, QInputDialog, QMessageBox

from main import MainWindow
from privacyguard.session_store import SessionStore
from privacyguard.ui import watermark_review
from privacyguard.ui.dialogs.watermark_progress import WatermarkProgress
from privacyguard.utils.export_transaction import ExportValidationError
from privacyguard.utils.watermark import inspect_page
from tests.unit.test_watermark import put


class OpenWatermarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["pg-watermark-tests"])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for name in ("question", "information", "warning", "critical", "exec"):
            p = patch.object(QMessageBox, name, return_value=QMessageBox.StandardButton.Yes)
            setattr(self, name, p.start())
            self.addCleanup(p.stop)
        self.w = MainWindow()
        self.w._session_store = SessionStore(self.root / "drafts")
        self.addCleanup(self.cleanup_window)
        self.w.show()

    def cleanup_window(self):
        self.w.close()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def fixture(self, name="样本", pages=2, marked=(0,), **kwargs):
        path = self.root / (name + ".pdf")
        with fitz.open() as doc:
            for i in range(pages):
                p = doc.new_page(width=410, height=520)
                p.insert_text((40, 56), "PRIVATE", fontsize=14)
                p.insert_text((42, 97), f"Public body {i}", fontsize=14)
                if i in marked:
                    put(p)
            doc.set_toc([[1, "Document", 1]])
            doc.save(path, **kwargs)
        return path

    def open(self, *args, **kwargs):
        path = self.fixture(*args, **kwargs)
        self.w._handle_dropped_files([str(path)])
        self.assertEqual(self.w.file_path, str(path))
        return path

    def finish_probe(self):
        for _ in range(8):
            probe = getattr(self.w, "_watermark_probe", None)
            if not probe or probe.banner:
                return probe.banner if probe else None
            probe.timer.stop()
            probe.peek()
        self.fail("超过抽查上限")

    def click(self, button):
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)

    def test_unknown_overlay_on_scan_and_text_pages_uses_same_prompt_and_undo(self):
        from tests.unit.test_watermark_overlay import CUSTOM, OFFICE, paper, overprint
        from privacyguard.utils.watermark_edit import fingerprint
        w = self.w
        path = self.root / "平铺核对.pdf"
        proofs = []
        with fitz.open() as doc:
            for label, scan in ((OFFICE, True), (CUSTOM, False)):
                page = paper(doc, scan=scan)
                put(page, label, angle=0, size=21, x=56, y=100)
                proofs.append(fingerprint(page))
                overprint(page, label)
            doc.save(path, deflate=True)
        original = path.read_bytes()
        w._handle_dropped_files([str(path)])
        banner = self.finish_probe()
        self.assertIsNotNone(banner)
        self.assertNotIn(OFFICE, banner.message.text())
        self.click(banner.accept)
        self.question.assert_not_called()
        self.warning.assert_not_called()
        self.assertEqual([fingerprint(p) for p in w.doc], proofs)
        w.undo()
        self.assertEqual([inspect_page(p).count for p in w.doc], [6, 6])
        w.redo()
        self.assertEqual([fingerprint(p) for p in w.doc], proofs)
        w.undo()
        w.btn_remove_watermark.click()
        self.assertEqual([fingerprint(p) for p in w.doc], proofs)
        self.assertEqual(path.read_bytes(), original)

    def test_picker_defers_probe_until_visible_and_yes_is_a_single_undoable_change(self):
        w = self.w
        path = self.fixture(marked=(1,))
        original = path.read_bytes()
        with patch.object(QFileDialog, "getOpenFileNames", return_value=([str(path)], "")), \
                patch.object(watermark_review, "inspect_page", wraps=inspect_page) as inspect:
            w.open_pdf()
            inspect.assert_not_called()
            for _ in range(100):
                QTest.qWait(10)
                if w._watermark_probe and w._watermark_probe.banner:
                    break
            banner = w._watermark_probe.banner
            self.assertTrue(banner.isVisible())
            self.assertIn("第 2 页", banner.message.text())
            self.assertNotIn("DRAFT", banner.message.text())
            self.assertFalse(w._pdf_modified)
            self.assertEqual(inspect.call_count, 2)
            self.click(banner.accept)
        self.question.assert_not_called()
        self.warning.assert_not_called()
        self.assertTrue(w._pdf_modified)
        self.assertEqual(len(w._undo_stack), 2)
        self.assertNotIn("DRAFT", w.doc[1].get_text())
        self.assertEqual(w.doc.get_toc(), [[1, "Document", 1]])
        self.assertTrue(w._session_store.load_draft(str(path))[0]["pdf_modified"])
        w.undo()
        self.assertIn("DRAFT", w.doc[1].get_text())
        w.redo()
        self.assertNotIn("DRAFT", w.doc[1].get_text())
        self.assertEqual(original, path.read_bytes())

    def test_decline_is_final_for_this_open_but_manual_still_works(self):
        w = self.w
        self.open()
        doc = w.doc
        self.click(self.finish_probe().decline)
        QTest.qWait(110)
        self.assertIsNone(w._watermark_probe)
        self.assertIs(doc, w.doc)
        self.assertEqual(len(w._undo_stack), 1)
        self.question.return_value = QMessageBox.StandardButton.No
        w.btn_remove_watermark.click()
        self.assertEqual(self.question.call_count, 1)
        self.assertNotIn("DRAFT", self.question.call_args.args[2])
        self.assertIs(w.doc, doc)
        self.question.return_value = QMessageBox.StandardButton.Yes
        w.btn_remove_watermark.click()
        self.assertNotIn("DRAFT", w.doc[0].get_text())

    def test_no_prompt_for_plain_or_unsampled_but_manual_checks_every_page(self):
        w = self.w
        self.open("plain", marked=())
        self.assertIsNone(self.finish_probe())
        self.question.assert_not_called()
        w.remove_case_file_watermark()
        self.information.assert_called_once()
        self.open("long", 10, (3,))
        self.assertIsNone(self.finish_probe())
        self.assertIn("DRAFT", w.doc[3].get_text())
        w.remove_case_file_watermark()
        self.assertNotIn("DRAFT", w.doc[3].get_text())

    def test_reopening_and_switching_prevent_stale_prompt_actions(self):
        w = self.w
        self.open("first")
        old = w._watermark_probe
        self.open("second")
        old.peek()
        self.assertIsNone(old.banner)
        second = w._watermark_probe
        prompt = self.finish_probe()
        self.open("third", marked=())
        second.accept()
        self.assertFalse(prompt.isVisible())
        self.assertIsNone(self.finish_probe())
        self.assertFalse(w._pdf_modified)
        self.assertFalse(self.question.called or self.warning.called or self.information.called)

    def test_existing_masks_survive_in_grid_and_scan_coverage_is_invalidated_selectively(self):
        w = self.w
        self.open()
        rect = QRectF(36, 36, 80, 24)
        w.page_data[0]["manual"] = [dict(rect=rect, replace_text="替代")]
        w.page_data[0]["_direction"] = dict(turn=180, whole=True, review=False)
        w._ocr_processed_pages = {0, 1}
        w._search_ocr_cache[0] = ["outdated"]
        w._capture_undo_state()
        self.assertIsNone(w._watermark_probe)
        w.set_page_view_mode(True)
        with patch.object(w, "_invalidate_grid_cache", wraps=w._invalidate_grid_cache) as invalidate:
            w.remove_case_file_watermark()
            invalidate.assert_any_call(0)
        self.warning.assert_not_called()
        self.assertEqual(w.page_data[0]["manual"], [dict(rect=rect, replace_text="替代")])
        self.assertEqual(w._ocr_processed_pages, {1})
        self.assertNotIn("_direction", w.page_data[0])
        self.assertFalse(w._search_ocr_cache)
        w.undo()
        self.assertEqual(w.page_data[0]["manual"], [dict(rect=rect, replace_text="替代")])
        self.assertEqual(w._ocr_processed_pages, {0, 1})
        self.assertIn("DRAFT", w.doc[0].get_text())

    def test_draft_recovery_and_image_session_are_not_interrupted(self):
        w = self.w
        path = self.open()
        w.page_data[0]["manual"] = [QRectF(20, 20, 30, 15)]
        w._capture_undo_state()
        self.open("other")
        w._handle_dropped_files([str(path)])
        self.assertEqual(len(w.page_data[0]["manual"]), 1)
        self.assertIsNone(w._watermark_probe)
        w._image_source = "picture"
        watermark_review.schedule(w)
        self.assertIsNone(w._watermark_probe)
        w._image_source = None
        w._draft_unresolved = True
        watermark_review.schedule(w)
        self.assertIsNone(w._watermark_probe)

    def test_abort_on_denied_access_changed_source_or_failed_validation(self):
        w = self.w
        self.open()
        original = w.doc
        with patch.object(w, "_ensure_edit_permission", return_value=False):
            self.click(self.finish_probe().accept)
        self.question.assert_not_called()
        self.assertIs(original, w.doc)
        with patch.object(type(w._source_revision), "verify", side_effect=ExportValidationError()):
            w.remove_case_file_watermark()
        self.assertIs(w.doc, original)
        self.assertIn("原件", self.warning.call_args.args[2])
        with patch("privacyguard.utils.watermark_edit.fingerprint", side_effect=[b"live", b"corrupt"]):
            w.remove_case_file_watermark()
        self.assertIs(w.doc, original)
        self.assertIn("DRAFT", w.doc[0].get_text())
        self.assertEqual(len(w._undo_stack), 1)
        self.assertFalse(w._watermark_running)

    def test_cancelling_during_scan_edit_and_reopen_leaves_original(self):
        w = self.w
        self.open(marked=(0, 1))
        other = self.fixture("other")
        original = w.doc
        advance = WatermarkProgress.advance
        for threshold in (0, 500, 999):
            def interrupt(dialog, msg, value, **kw):
                if value >= threshold:
                    w._handle_dropped_files([str(other)])
                    w.close()
                    dialog.cancel()
                advance(dialog, msg, value, **kw)
            with patch.object(WatermarkProgress, "advance", interrupt):
                w.remove_case_file_watermark()
            self.assertIs(w.doc, original)
            self.assertTrue(w.isVisible())
            self.assertFalse(w._pdf_modified)
            self.assertEqual(len(w._undo_stack), 1)
            self.assertFalse(w._watermark_running)
        self.warning.assert_not_called()

    def test_no_prompt_for_permission_or_signature_uncertainty_or_a_busy_session(self):
        w = self.w
        self.open(marked=(0, 1))
        with patch.object(fitz.Document, "get_sigflags", return_value=3):
            self.assertIsNone(self.finish_probe())
        with patch.object(fitz.Document, "get_sigflags", side_effect=ValueError):
            watermark_review.schedule(w)
            self.assertIsNone(self.finish_probe())
        w._pdf_export_running = True
        watermark_review.schedule(w)
        w._pdf_export_running = False
        self.assertIsNone(w._watermark_probe)

    def test_encrypted_pdf_keeps_authentication_and_edit_gate_and_reopens_draft(self):
        w = self.w
        path = self.fixture(encryption=fitz.PDF_ENCRYPT_AES_256,
                            owner_pw="test-edit", user_pw="test-open", permissions=fitz.PDF_PERM_COPY)
        before = path.read_bytes()
        with patch("main.PasswordOpenDialog") as ask:
            ask.return_value.exec.return_value = QDialog.DialogCode.Accepted
            ask.return_value.password = "test-open"
            ask.return_value.action = "open"
            w._handle_dropped_files([str(path)])
            with patch.object(QInputDialog, "getText", return_value=("", False)):
                self.click(self.finish_probe().accept)
                self.assertFalse(w._pdf_modified)
                self.assertIn("DRAFT", w.doc[0].get_text())
            with patch.object(QInputDialog, "getText", return_value=("test-edit", True)):
                w.remove_case_file_watermark()
            self.warning.assert_not_called()
            self.assertTrue(w._pdf_modified)
            self.assertEqual(w.pdf_open_password, "test-open")
            self.assertNotIn("DRAFT", w.doc[0].get_text())
            with fitz.open(stream=w._undo_stack[-1]["pdf_bytes"]) as copy:
                self.assertTrue(copy.needs_pass)
                self.assertTrue(copy.authenticate("test-open"))
                self.assertNotIn("DRAFT", copy[0].get_text())
            self.open("another")
            w._handle_dropped_files([str(path)])
            self.assertIsNone(w._watermark_probe)
            self.assertNotIn("DRAFT", w.doc[0].get_text())
            self.assertTrue(w._pdf_modified)
            w.undo()
            self.assertIn("DRAFT", w.doc[0].get_text())
            self.assertEqual(before, path.read_bytes())

    def test_copy_restriction_skips_automatic_text_inspection(self):
        with patch("main.PasswordOpenDialog") as ask:
            ask.return_value.exec.return_value = QDialog.DialogCode.Accepted
            ask.return_value.password = "test-open"
            ask.return_value.action = "open"
            self.open(encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="test-edit", user_pw="test-open",
                      permissions=fitz.PDF_PERM_PRINT)
        with patch.object(watermark_review, "inspect_page") as inspect:
            self.assertIsNone(self.finish_probe())
            inspect.assert_not_called()

    def test_mixed_removable_and_unsupported_reports_page_and_draft_failure(self):
        w = self.w
        path = self.root / "mixed.pdf"
        with fitz.open() as doc:
            for i in range(2):
                p = doc.new_page()
                put(p, render_mode=4 if i else 0)
            doc.save(path)
        w._handle_dropped_files([str(path)])
        with patch.object(w._session_store, "save_draft", return_value=None):
            self.click(self.finish_probe().accept)
        self.assertNotIn("DRAFT", w.doc[0].get_text())
        self.assertIn("DRAFT", w.doc[1].get_text())
        self.assertIn("第 2 页", w.info_bar_message)
        self.assertIn("草稿未保存", w.info_bar_message)
        w.undo()
        self.assertIn("DRAFT", w.doc[0].get_text())

    def test_unanchored_off_sheet_credentials_are_reported_without_authorizing_deletion(self):
        path = self.root / "isolated.pdf"
        with fitz.open() as doc:
            put(doc.new_page(), "示例" + "0"*17, y=-250, alpha=.15, size=21)
            doc.save(path)
        w = self.w
        w._handle_dropped_files([str(path)])
        self.assertIsNone(self.finish_probe())
        w.btn_remove_watermark.click()
        self.assertFalse(w._pdf_modified)
        self.assertIn("页外", self.warning.call_args.args[2])
        self.assertNotIn("示例", self.warning.call_args.args[2])
        with fitz.open() as doc:
            put(doc.new_page())
            put(doc.new_page(), "示例" + "0"*17, y=-250, alpha=.15, size=21)
            path = self.root / "partial.pdf"
            doc.save(path)
        w._handle_dropped_files([str(path)])
        self.click(self.finish_probe().accept)
        self.assertTrue(w._pdf_modified)
        self.assertIn("第 2 页", w.info_bar_message)
        self.assertIn("页外", w.info_bar_message)
        self.assertTrue(inspect_page(w.doc[1]).uncertain)

    def test_mixed_templates_and_split_operands_reopen_as_one_undoable_edit(self):
        from privacyguard.utils.watermark_edit import fingerprint
        from tests.unit.test_watermark_tiles import fixture
        from tests.unit.test_watermark_patterns import WRAPPED, CUSTOM, NUMBER

        path = self.root / "patterns.pdf"
        expected = []
        with fitz.open() as doc:
            for turn, label in enumerate((WRAPPED, CUSTOM, "示例" + NUMBER)):
                _, proof = fixture(doc, label=label, split=not turn, rotation=90 * turn)
                expected.append(proof)
            doc.save(path)
        before = path.read_bytes()
        w = self.w
        w._handle_dropped_files([str(path)])
        banner = self.finish_probe()
        self.assertNotIn(NUMBER, banner.message.text())
        self.click(banner.accept)
        self.warning.assert_not_called()
        self.assertTrue(w._pdf_modified)
        for action in (None, w.undo, w.redo):
            if action:
                action()
            with fitz.open(stream=w.doc.tobytes()) as copy:
                if action == w.undo:
                    self.assertEqual([inspect_page(p).count for p in copy], [15, 15, 15])
                else:
                    self.assertEqual([fingerprint(p) for p in copy], expected)
        self.assertEqual(before, path.read_bytes())

    def test_serialized_alias_of_old_overlay_aborts_before_undo_or_draft_change(self):
        from tests.unit.test_watermark_tiles import fixture
        path = self.root / "alias.pdf"
        with fitz.open() as doc:
            p, _ = fixture(doc)
            doc.xref_set_key(p.xref, "ExtraCopy", f"{p.get_contents()[0]} 0 R")
            doc.save(path)
        w = self.w
        w._handle_dropped_files([str(path)])
        original = w.doc
        before = len(w._undo_stack)
        with patch.object(w._session_store, "save_draft") as draft:
            self.click(self.finish_probe().accept)
            draft.assert_not_called()
        self.assertIn("仍引用", self.warning.call_args.args[2])
        self.assertIs(original, w.doc)
        self.assertFalse(w._pdf_modified)
        self.assertEqual(len(w._undo_stack), before)
        self.assertEqual(inspect_page(w.doc[0]).count, 15)

    def test_first_six_samples_stop_on_soft_budget_without_extra_pages(self):
        w = self.w
        self.open(pages=50, marked=(1,))
        with patch.object(watermark_review, "perf_counter", side_effect=[0., .05]), \
                patch.object(watermark_review, "inspect_page", wraps=inspect_page) as inspect:
            self.assertIsNone(self.finish_probe())
            self.assertEqual(inspect.call_count, 1)
        self.assertFalse(w._pdf_modified)

    def test_export_preserve_sanitize_raster_and_encrypted_leave_original_intact(self):
        w = self.w
        path = self.open()
        before = path.read_bytes()
        self.click(self.finish_probe().accept)
        w.page_data[0]["manual"] = [QRectF(36, 36, 80, 24)]
        w._capture_undo_state()
        for policy, password in (("preserve", ""), ("sanitize", ""), ("raster", ""), ("preserve", "test-open")):
            dest = self.root / f"{policy}-{bool(password)}.pdf"
            w.pdf_open_password = password
            with self.subTest(policy=policy, encrypted=bool(password)), \
                    patch.object(QFileDialog, "getSaveFileName", return_value=(str(dest), "")), \
                    patch("privacyguard.ui.dialogs.pdf_export_options_dialog.choose_pdf_export_policy",
                          return_value=(policy, "")):
                w.save_pdf()
                self.critical.assert_not_called()
                with fitz.open(dest) as result:
                    if password:
                        self.assertTrue(result.needs_pass)
                        self.assertTrue(result.authenticate(password))
                    self.assertEqual(len(result), 2)
                    p = result[0]
                    self.assertNotIn("DRAFT", p.get_text())
                    self.assertNotIn("PRIVATE", p.get_text())
                    if policy != "raster":
                        self.assertIn("Public body 0", p.get_text())
                        self.assertEqual(result.get_toc(), [[1, "Document", 1]])
                    else:
                        self.assertTrue(p.get_images())
                    pix = p.get_pixmap()
                    self.assertEqual(pix.pixel(50, 50), (0, 0, 0))
                    self.assertEqual(pix.pixel(110, 379), (255, 255, 255))
        self.assertEqual(path.read_bytes(), before)
