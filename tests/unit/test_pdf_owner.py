# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Native PDF work is single-threaded, including cancel and close paths."""

import threading
import time
from contextlib import ExitStack
from io import BytesIO
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import fitz
from PIL import Image
from PyQt6.QtCore import QThread
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest

from privacyguard.ocr.rapidocr import RapidOCREngine
from privacyguard.utils.pdf_owner import PdfOwner, retire_pdf_worker, start_pdf_worker
from privacyguard.workers.image_merge import ImageMergeWorker
from privacyguard.workers.inspection_worker import InspectionWorker
from privacyguard.workers.ocr_worker import OCRWorker
from privacyguard.workers.search_worker import DocSearchWorker


def sample():
    image = Image.new("RGB", (140, 80), "white")
    image.paste("black", (10, 15, 100, 30))
    stream = BytesIO()
    image.save(stream, format="PNG")
    with fitz.open() as d:
        p = d.new_page(width=250, height=175)
        p.insert_text((24, 20), "13800001234")
        p.insert_image(fitz.Rect(20, 35, 160, 115), stream=stream.getvalue())
        d.new_page(width=250, height=175).insert_text((24, 20), "13800001234")
        return d.tobytes(), stream.getvalue()


class TestPdfThreadOwnership(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["pg-tests"])

    def finish(self, worker):
        deadline = time.monotonic() + 10
        while worker.isRunning() and time.monotonic() < deadline:
            QTest.qWait(5)
        if worker.isRunning():
            worker.requestInterruption()
            retire_pdf_worker(worker)
            worker.wait(5000)
            self.fail("worker failed to return to the event loop")
        self.app.processEvents()
        self.assertIsNone(worker._pdf_owner._document)

    def test_native_calls_confined_to_ui_ocr_is_off_thread(self):
        primary = threading.get_ident()
        payload, image = sample()
        calls = []
        inference = []

        def wrap_method(cls, name):
            old = getattr(cls, name)

            def tracked(*args, **kw):
                calls.append((name, threading.get_ident()))
                return old(*args, **kw)

            return patch.object(cls, name, tracked)

        def ocr(*args, **kwargs):
            inference.append(threading.get_ident())
            return []

        with TemporaryDirectory() as folder, ExitStack() as stack:
            for cls, names in (
                (fitz.Document, ["__init__", "load_page", "close", "save"]),
                (fitz.Page, ["get_pixmap", "search_for", "get_text", "get_drawings", "insert_image"]),
                (fitz.Rect, ["transform", "round", "intersect"]),
            ):
                for name in names:
                    stack.enter_context(wrap_method(cls, name))
            stack.enter_context(patch.object(RapidOCREngine, "__init__", return_value=None))
            stack.enter_context(patch.object(RapidOCREngine, "is_available", return_value=True))
            stack.enter_context(patch.object(RapidOCREngine, "recognize", ocr))
            stack.enter_context(patch("privacyguard.ocr.search_content.model_signature", return_value="fixture"))
            path = Path(folder) / "sample.png"
            path.write_bytes(image)
            dest = Path(folder) / "result.pdf"
            first = OCRWorker("", [r"1[3-9]\d{9}"], False, "", 1, 0, 0, pdf_bytes=payload)
            search = DocSearchWorker(payload, "13800001234", {})
            extra = InspectionWorker(payload, 0)
            merge = ImageMergeWorker([str(path)], str(dest))
            results = []
            hits = []
            issues = []
            scanned = []
            first.finished_signal.connect(results.append)
            first.error_signal.connect(issues.append)
            search.finished_signal.connect(hits.append)
            search.error_signal.connect(issues.append)
            extra.result.connect(lambda i, c, s: scanned.append(i))
            extra.failed.connect(issues.append)
            merge.error_signal.connect(issues.append)
            for worker in [first, search, extra, merge]:
                start_pdf_worker(worker)
                self.finish(worker)
            self.assertEqual(issues, [])
            self.assertEqual(results[0]["__scan_meta__"]["completed"], [0, 1])
            self.assertEqual(hits, [2])
            self.assertEqual(scanned, [0])
            self.assertTrue(dest.is_file())
            self.assertTrue(any(name == "insert_image" for name, _ in calls))
            self.assertTrue(any(name == "get_pixmap" for name, _ in calls))
            self.assertTrue(any(name == "search_for" for name, _ in calls))
            self.assertFalse([name for name, ident in calls if ident != primary])
            self.assertGreaterEqual(len(inference), 3)
            self.assertNotIn(primary, inference)

    def test_queued_open_can_be_retired_before_gui_waits(self):
        class Queued(QThread):
            def run(self):
                self.called = False
                self.cancelled = False
                try:
                    self._pdf_owner.call(lambda: setattr(self, "called", True))
                except InterruptedError:
                    self.cancelled = True
                finally:
                    self._pdf_owner.close()

        worker = Queued()
        start_pdf_worker(worker)
        end = time.monotonic() + 3
        while worker._pdf_owner._pending is None and time.monotonic() < end:
            time.sleep(0.002)
        worker.requestInterruption()
        retire_pdf_worker(worker)
        self.assertTrue(worker.wait(2000))
        self.app.processEvents()
        self.assertTrue(worker.cancelled)
        self.assertFalse(worker.called)

    def test_queued_error_does_not_expose_message_or_strand_next_call(self):
        class Fault(QThread):
            def run(self):
                def fail():
                    raise ValueError("SYNTHETIC_SOURCE_TEXT")

                try:
                    self._pdf_owner.call(fail)
                except RuntimeError as exc:
                    self.failure = str(exc)
                self.answer = self._pdf_owner.call(lambda: 42)

        worker = Fault()
        start_pdf_worker(worker)
        self.finish(worker)
        self.assertEqual(worker.failure, "ValueError")
        self.assertEqual(worker.answer, 42)

    def test_inline_use_does_not_require_dispatch(self):
        owner = PdfOwner()
        owner.open(fitz.open)
        owner.read(lambda d: d.new_page() and None)
        self.assertEqual(len(owner), 1)
        owner.close()
        owner.retire()
        with self.assertRaises(InterruptedError):
            owner.open(fitz.open)
