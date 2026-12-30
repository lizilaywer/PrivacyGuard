# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Cross-check history, draft sidecars and bookmark/page identity."""
from pathlib import Path
from types import MethodType, SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch

import fitz
from PyQt6.QtCore import QRectF

from main import MainWindow, QMessageBox
from privacyguard.session_store import SessionStore
from privacyguard.utils.helpers_pdf import snapshot_page_data, restore_page_data
from privacyguard.utils.temp_manager import TempFileManager


class WorkspaceRecovery(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        source = Path(td.name) / "demo.pdf"
        with fitz.open() as doc:
            doc.new_page()
            doc.new_page()
            doc.set_toc([[1, "Public", 1], [1, "Secret", 2]])
            doc.save(source)
        w = self.w = SimpleNamespace(
            doc=fitz.open(source), file_path=str(source), word_doc=None, doc_type="pdf",
            _pdf_modified=False, _restoring_snapshot=False, current_page=0, page_view_mode=False,
            _session_store=SessionStore(str(Path(td.name) / "drafts")), temp_manager=TempFileManager(),
            _draft_timer=Mock(), _draft_pdf_bytes_pending=False,
            _ocr_processed_pages=set(), _undo_stack=[], _redo_stack=[], _UNDO_MAX=20,
            _undo_spill_files=set(), _search_ocr_cache={}, _invalidate_grid_cache=Mock(),
            render_view=Mock(), _refresh_undo_redo_buttons=Mock(), _set_info_bar_message=Mock(),
            btn_save=Mock(), current_color=Mock(red=lambda: 0, green=lambda: 0, blue=lambda: 0),
            bookmark_redact_enabled=True, custom_keyword_rules=[], bookmark_panel=Mock(),
            page_data={i: {"manual": [], "ocr": []} for i in (0, 1)})
        self.addCleanup(w.temp_manager.cleanup)
        self.addCleanup(lambda: w.doc.close())
        for method in ("_seed_undo_baseline", "_apply_snapshot", "_capture_undo_state",
                       "_refresh_derived_state_after_restore", "_build_undo_snapshot",
                       "_spill_oversized_undo_bytes", "_sweep_undo_spill_files",
                       "_flush_session_draft", "_load_pdf_toc", "_compute_display_toc",
                       "_collect_active_toc_rules", "_maybe_restore_session_draft", "undo", "redo"):
            setattr(w, method, MethodType(getattr(MainWindow, method), w))
        w._load_pdf_toc()
        w._seed_undo_baseline()
        self.hit = {"rect": QRectF(10, 20, 30, 10), "replace_text": "乙",
                    "rule": "全文查找", "group": "a12", "part": 0}

    def test_permission_change_is_visible(self):
        from privacyguard.ui.dialogs.pdf_export_options_dialog import confirm_output_permissions
        w = self.w
        w._source_restricted = True
        w.pdf_open_password = "example"
        w.pdf_edit_password = ""
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as ask:
            self.assertFalse(confirm_output_permissions(w))
            ask.assert_called_once()
            w.pdf_edit_password = "example2"
            self.assertTrue(confirm_output_permissions(w))
            ask.assert_called_once()

    def test_next_mask_recreates_structural_draft_after_publication(self):
        from privacyguard.session_store import finish_draft
        w = self.w
        w.doc[0].set_rotation(90)
        w._pdf_modified = True
        w._draft_pdf_bytes_pending = True
        w._flush_session_draft()
        self.assertTrue(w._session_store.has_draft(w.file_path))
        self.assertFalse(finish_draft(w))
        self.assertFalse(w._session_store.has_draft(w.file_path))
        self.assertFalse(any(Path(w._session_store.base_dir).glob("*.pdfsnap")))
        w.page_data[0]["manual"].append(self.hit)
        w._flush_session_draft()
        draft, match = w._session_store.load_draft(w.file_path)
        self.assertEqual(match, "exact")
        self.assertIsNotNone(draft)
        with fitz.open(stream=w._session_store.load_pdf_snap(w.file_path, draft)) as saved:
            self.assertEqual(saved[0].rotation, 90)
        self.assertEqual(restore_page_data(draft["page_data"])[0]["manual"], [self.hit])

    def test_capture_freezes_even_one_unmerged_rectangle(self):
        from privacyguard.utils.helpers_pdf import effective_pdf_export_masks
        original = self.hit["rect"].getRect()
        self.w.page_data[0]["manual"].append(self.hit)
        data = effective_pdf_export_masks(self.w.page_data)
        self.hit["rect"].translate(35, 0)
        self.hit["replace_text"] = "CHANGED"
        self.w.page_data[0]["manual"].clear()
        hit, = data[0]["manual"]
        self.assertEqual(hit["rect"].getRect(), original)
        self.assertEqual(hit["replace_text"], "乙")

    def test_metadata_only_still_shows_choice(self):
        from privacyguard.ui.dialogs import pdf_export_options_dialog as dialog
        self.w.doc.set_metadata({"author": "example"})
        with patch.object(dialog, "PdfExportOptionsDialog") as popup:
            popup.return_value.exec.return_value = dialog.QDialog.DialogCode.Rejected
            policy, _ = dialog.choose_pdf_export_policy(None, self.w.doc)
            popup.assert_called_once()
            self.assertIsNone(policy)

    def test_legacy_and_group_snapshot_fields(self):
        self.w.page_data[1]["ocr"].append(self.hit)
        restored = restore_page_data(snapshot_page_data(self.w.page_data))
        self.assertEqual(restored[1]["ocr"][0], self.hit)
        old = restore_page_data({0: {"manual": [(0, 2, 7, 8, "甲")]}})
        self.assertEqual(old[0]["manual"][0]["replace_text"], "甲")

    def test_reset_has_independent_baseline_even_after_eviction(self):
        w = self.w
        for i in range(22):
            w.page_data[0]["manual"].append(QRectF(i*2, 12, 2, 3))
            w._capture_undo_state()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            MainWindow.reset_document(w)
        self.assertEqual(w.page_data[0]["manual"], [])
        self.assertEqual(len(w._undo_stack), 1)
        self.assertFalse(w._redo_stack)

    def test_scan_coverage_and_changes_reach_disk_after_undo(self):
        w = self.w
        w._ocr_processed_pages = {0, 1}
        w.page_data[0]["ocr"].append(self.hit)
        w._capture_undo_state()
        w.page_data[0]["ocr"].clear()
        w._capture_undo_state()
        w._flush_session_draft()
        w._draft_timer.reset_mock()
        w.undo()
        self.assertEqual(w._ocr_processed_pages, {0, 1})
        self.assertTrue(w._draft_timer.start.called or w._draft_timer.stop.called)
        w._flush_session_draft()
        draft, _ = w._session_store.load_draft(w.file_path)
        self.assertEqual(draft["processed_pages"], [0, 1])
        self.assertEqual(restore_page_data(draft["page_data"])[0]["ocr"][0], self.hit)

    def test_lost_corrupt_or_mismatched_structure_never_replays_masks(self):
        w = self.w
        w.page_data[1]["ocr"].append(self.hit)
        data = snapshot_page_data(w.page_data)
        w.page_data[1]["ocr"].clear()
        for fake in (None, b"damaged", w.doc.tobytes()):
            with self.subTest(damage=type(fake)):
                w._session_store.save_draft(w.file_path, data, pdf_modified=True,
                                            pdf_bytes=w.doc.tobytes())
                draft, _ = w._session_store.load_draft(w.file_path)
                snap = Path(w._session_store.base_dir) / draft["pdf_snap"]
                if fake is None:
                    snap.unlink()
                else:
                    snap.write_bytes(fake)
                with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
                     patch.object(QMessageBox, "warning") as warning:
                    self.assertFalse(w._maybe_restore_session_draft())
                    warning.assert_called()
                self.assertFalse(w.page_data[1]["ocr"])
                self.assertIsNotNone(w._session_store.load_draft(w.file_path)[0])

    def test_failed_json_commit_preserves_last_complete_pair(self):
        store, src = self.w._session_store, self.w.file_path
        data = snapshot_page_data(self.w.page_data)
        store.save_draft(src, data, pdf_modified=True, pdf_bytes=b"original")
        import os
        replace = os.replace

        def fail_metadata(src, dst):
            if str(dst).endswith(".json"):
                raise PermissionError
            return replace(src, dst)

        with patch("os.replace", side_effect=fail_metadata):
            self.assertIsNone(store.save_draft(src, data, pdf_modified=True, pdf_bytes=b"new"))
        self.assertEqual(store.load_pdf_snap(src), b"original")

    def test_damaged_spill_keeps_current_doc_and_stacks(self):
        w = self.w
        w._UNDO_BYTES_BUDGET = 1
        for i in range(3):
            w.doc.new_page()
            w.page_data[2+i] = {"manual": [], "ocr": []}
            w._pdf_modified = True
            w._capture_undo_state(structural=True)
        self.assertTrue(w._undo_spill_files)
        self.assertTrue(w._undo_spill_files.issubset(set(w.temp_manager.temp_files)))
        w.undo()
        snap = w._undo_stack[-2]
        Path(snap["pdf_spill_path"]).write_bytes(b"not the correct snapshot")
        before = len(w.doc), len(w._undo_stack), len(w._redo_stack)
        with patch.object(QMessageBox, "warning"):
            w.undo()
        self.assertEqual((len(w.doc), len(w._undo_stack), len(w._redo_stack)), before)
        w.temp_manager.cleanup()
        self.assertFalse(any(Path(s).exists() for s in w._undo_spill_files))
