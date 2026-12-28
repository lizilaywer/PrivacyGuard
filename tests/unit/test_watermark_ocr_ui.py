# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Exercise asynchronous page result guards without a model or window."""
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

from PyQt6.QtCore import QRectF

from privacyguard.ui import watermark_ocr
from privacyguard.utils.pdf_hits import grouped_parts


class Signal:
    def connect(self, target, *_):
        self.target = target


class PageRead(unittest.TestCase):
    def setUp(self):
        self.entry = {"ocr": [], "manual": []}
        self.window = SimpleNamespace(
            doc=MagicMock(), _source_revision=Mock(), _document_generation=12,
            current_page=2, page_data={2: self.entry}, active_worker=None,
            file_path="never-opened", use_enhance=False, scan_level=1.5,
            offset_x=0, offset_w=0, _pdf_auth_password="test", _pdf_modified=True,
            active_rules=["__SEAL_DETECTION__"], custom_keywords="材料", custom_keyword_rules=[],
            btn_scan=Mock(), btn_cancel_scan=Mock(), btn_save=Mock(), progress=Mock(),
            _sync_ui_mode=Mock(), _refresh_undo_redo_buttons=Mock(), refresh_review=Mock(),
            _ensure_edit_permission=Mock(return_value=True), _capture_undo_state=Mock(),
            _set_info_bar_message=Mock(), show_pending_review=Mock())
        watermark_ocr.remember(self.window)
        self.thread = SimpleNamespace(page_result_signal=Signal(), finished_signal=Signal(),
                                      progress_signal=Signal(), finished=Signal(), deleteLater=Mock(),
                                      interference_pages={2: (3, False)})
        self.factory = Mock(return_value=self.thread)
        self.hits = grouped_parts([QRectF(12, 23, 44, 15)], "", "wm-q", rule_id="q",
                                  action="scan", origin="watermark", status="suggested", kind="deep")
        for name in ("page_fingerprint", "start_pdf_worker"):
            guard = patch.object(watermark_ocr, name, return_value="snapshot")
            setattr(self, name, guard.start())
            self.addCleanup(guard.stop)

    def deliver(self, **changes):
        watermark_ocr.start(self.window, self.factory, {})
        self.thread.page_result_signal.target(2, self.hits)
        self.thread.finished_signal.target({"__scan_meta__": dict({"completed": [2]}, **changes)})
        self.assertNotIn("_pending", self.entry)

    def test_only_commit_own_page_on_actual_finish(self):
        self.deliver()
        self.assertEqual(self.factory.call_args.kwargs["deep_page"], 2)
        self.assertEqual(self.factory.call_args.args[1], [])
        self.assertEqual(self.factory.call_args.kwargs["pdf_bytes"], self.window.doc.tobytes())
        self.thread.finished.target()
        self.assertIsNone(self.window.active_worker)
        self.assertEqual(self.entry["_pending"], self.hits)
        self.assertEqual(self.entry["ocr"] + self.entry["manual"], [])
        self.window.show_pending_review.assert_called_once()
        self.window._capture_undo_state.assert_called_once()
        self.thread.finished.target()
        self.window._capture_undo_state.assert_called_once()

    def test_no_commit_on_failure_or_cancellation(self):
        for args in [dict(failed=True), dict(cancelled=True), dict(issues={2: ["x"]}), dict(completed=[1])]:
            self.deliver(**args)
            self.thread.finished.target()
            self.assertNotIn("_pending", self.entry)
            self.assertIsNone(self.window.active_worker)

    def test_stale_or_replaced_document(self):
        self.deliver()
        self.window._document_generation += 1
        self.thread.finished.target()
        self.deliver()
        self.window._source_revision = Mock()
        self.thread.finished.target()
        self.deliver()
        self.page_fingerprint.return_value = "changed"
        self.thread.finished.target()
        self.deliver()
        self.window._source_revision.verify.side_effect = OSError()
        self.thread.finished.target()
        self.assertNotIn("_pending", self.entry)
        self.window._capture_undo_state.assert_not_called()

    def test_newer_job_is_never_retired(self):
        self.deliver()
        other = self.window.active_worker = Mock()
        self.thread.finished.target()
        self.assertIs(self.window.active_worker, other)
        self.assertNotIn("_pending", self.entry)

    def test_original_selection_and_permission(self):
        terms = [{"find": "2025年", "replace": "2026"}]
        watermark_ocr.remember(self.window, terms)
        self.window._ensure_edit_permission.return_value = False
        watermark_ocr.start(self.window, self.factory, {})
        self.factory.assert_not_called()
        self.window._ensure_edit_permission.return_value = True
        self.deliver()
        kwargs = self.factory.call_args.kwargs
        self.assertEqual(kwargs["custom_keyword_rules"], terms)
        self.assertEqual(kwargs["rule_name_pairs"], [("全文查找", ".")])
        self.assertFalse(self.factory.call_args.args[3])
        self.thread.finished.target()
        watermark_ocr.remember(self.window)
        self.assertFalse(self.window._watermark_terms)
