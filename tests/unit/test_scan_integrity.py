# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Scan status, lifetime and mixed-page failure isolation."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import fitz
import numpy as np
from PyQt6.QtCore import QObject, QRectF, pyqtSignal
from PyQt6.QtWidgets import QApplication

from main import MainWindow, QMessageBox
from privacyguard.ocr.mixed_pdf import collect_image_block_ocr_hits
from privacyguard.ocr.rapidocr import RapidOCREngine
from privacyguard.utils.exceptions import OCRInspectionError
from privacyguard.utils.worker_lifecycle import connect_current_worker
from privacyguard.workers.ocr_worker import OCRWorker


class ScanIntegrity(unittest.TestCase):
    def worker(self, rules=None, image=False, **kwargs):
        with fitz.open() as doc:
            for i in range(2):
                p = doc.new_page(width=240, height=120)
                p.insert_text((20, 30), "13800001234")
                if image and i == 0:
                    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 90, 60), 0)
                    pix.clear_with(255)
                    p.insert_image(fitz.Rect(20, 40, 110, 100), pixmap=pix)
            return OCRWorker("", rules or [r"1[3-9]\d{9}"], False, "", 1, 0, 0,
                             pdf_bytes=doc.tobytes(), **kwargs)

    def scan(self, worker):
        results, done, errors = {}, [], []
        worker.finished_signal.connect(done.append)
        worker.page_result_signal.connect(lambda n, hits: results.update({n: hits}))
        worker.error_signal.connect(errors.append)
        worker.run()
        self.assertEqual(errors, [])
        self.assertEqual(len(done), 1)
        return results, done[0]["__scan_meta__"]

    def test_text_only_never_initializes_ocr(self):
        with patch.object(RapidOCREngine, "__init__", side_effect=AssertionError) as init:
            pages, meta = self.scan(self.worker())
        init.assert_not_called()
        self.assertEqual(meta["completed"], [0, 1])
        self.assertTrue(all(len(pages[p]) == 1 for p in (0, 1)))

    def test_image_engine_failure_keeps_text_and_next_page(self):
        with patch.object(RapidOCREngine, "is_available", return_value=False):
            pages, meta = self.scan(self.worker(image=True))
        self.assertEqual(meta["completed"], [1])
        self.assertIn(0, meta["issues"])
        self.assertTrue(all(len(pages[p]) == 1 for p in (0, 1)))

    def test_low_contrast_cannot_swallow_failure(self):
        with self.assertRaises(OCRInspectionError):
            collect_image_block_ocr_hits(None, ["foo"], 1, Mock(), Mock(), Mock(),
                image_clip_rects=[(0, 0, 250, 250)],
                render_clip_fn=lambda *args: np.full((8, 8, 3), 246, np.uint8),
                on_block_failure_fn=Mock(side_effect=OCRInspectionError("synthetic")))

    def test_detector_failure_does_not_cancel_other_detector(self):
        worker = self.worker(["__SEAL_DETECTION__", "__SIGNATURE_DETECTION__"],
                             seal_detection_enabled=True, signature_detection_enabled=True)
        with patch.object(RapidOCREngine, "is_available", return_value=True), \
             patch.object(worker, "_detect_seals", side_effect=RuntimeError), \
             patch.object(worker, "_detect_signatures", return_value=[QRectF(10, 8, 40, 13)]) as sig:
            pages, meta = self.scan(worker)
        self.assertEqual(sig.call_count, 2)
        self.assertEqual(meta["completed"], [])
        self.assertEqual(set(meta["issues"]), {0, 1})
        self.assertEqual(pages[0][0]["rule"], "签名手印")

    def test_cancelled_inside_worker_remains_cancelled_after_return(self):
        worker = self.worker()
        flag = []
        worker.page_result_signal.connect(lambda *args: flag.append(True))
        with patch.object(worker, "isInterruptionRequested", side_effect=lambda: bool(flag)):
            pages, meta = self.scan(worker)
        self.assertEqual(list(pages), [0])
        self.assertTrue(meta["cancelled"])
        self.assertEqual(meta["completed"], [0])
        self.assertFalse(worker.isInterruptionRequested())

    def test_queued_results_reject_changed_page_generation(self):
        class Task(QObject):
            event = pyqtSignal(int)

        app = QApplication.instance() or QApplication(["pg-scan-state-test"])
        worker = Task()
        target = SimpleNamespace(active_worker=worker, _document_generation=8)
        slot = Mock()
        connect_current_worker(target, "active_worker", worker, worker.event, slot)
        worker.event.emit(1)
        target._document_generation += 1
        app.processEvents()
        slot.assert_not_called()

    def test_history_blocked_until_finish_signal_processed(self):
        for attr in ("active_worker", "_search_worker", "_region_ocr_worker", "_pdf_export_running"):
            target = SimpleNamespace(doc=True, _undo_stack=[1, 2], _redo_stack=[3],
                                     _apply_snapshot=Mock(), _set_info_bar_message=Mock())
            setattr(target, attr, Mock(isRunning=Mock(return_value=False)))
            with self.subTest(attr=attr), patch.object(QMessageBox, "question") as question:
                MainWindow.undo(target)
                MainWindow.redo(target)
                MainWindow.reset_document(target)
                target._apply_snapshot.assert_not_called()
                question.assert_not_called()
                self.assertEqual(target._undo_stack, [1, 2])
                self.assertEqual(target._redo_stack, [3])

    def test_finishing_while_cancel_confirmation_is_open(self):
        worker = Mock()
        target = SimpleNamespace(active_worker=worker, active_task_type="scan",
                                 _set_info_bar_message=Mock(), btn_cancel_scan=Mock())

        def finish(*args):
            target.active_worker = None
            return QMessageBox.StandardButton.Yes

        with patch.object(QMessageBox, "question", side_effect=finish):
            MainWindow.cancel_ocr_scan(target)
        worker.requestInterruption.assert_not_called()

    def test_failed_page_keeps_previous_masks_without_claiming_coverage(self):
        entry = {"manual": [], "ocr": [{"rect": QRectF(12, 10, 90, 15), "rule": "电话"}]}
        model = SimpleNamespace(page_data={0: entry}, _scan_issues={0: ["图片未检查"]},
                                _ocr_processed_pages=set(), _maybe_refresh_visible_page=Mock())
        MainWindow._on_ocr_page_result(model, 0, [])
        self.assertEqual(model._ocr_processed_pages, set())
        self.assertEqual(len(entry["ocr"]), 1)
