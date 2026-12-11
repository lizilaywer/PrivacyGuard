# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Regressions for wrong-page masking, stale signals and canceled imports."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import fitz
from PyQt6.QtCore import QCoreApplication, QObject, QRectF, QUrl, pyqtSignal

from main import MainWindow, QFileDialog
from privacyguard.ui.word_preview_resources import WordPreviewResources
from privacyguard.utils.document_import import check_import_candidate
from privacyguard.utils.export_transaction import save_verified_pdf
from privacyguard.utils.helpers_pdf import build_result_doc_from_segments, crop_vertical_region_from_page
from privacyguard.utils.pdf_regions import PdfRegionTarget, crop_page_hits
from privacyguard.utils.worker_lifecycle import connect_current_worker


class PdfRegionTests(unittest.TestCase):
    def test_rotated_clips_preserve_selected_text_and_position(self):
        for rotation in (0, 90, 180, 270):
            with self.subTest(rotation=rotation), fitz.open() as source:
                page = source.new_page(width=420, height=570)
                words = ("TOPLEFT", "TOPRIGHT", "BOTTOMLEFT", "BOTTOMRIGHT")
                for text, xy in zip(words, ((25, 75), (310, 75), (25, 475), (310, 475))):
                    page.insert_text(xy, text)
                page.set_cropbox(fitz.Rect(10, 35, 405, 550))
                page.set_rotation(rotation)
                height = page.rect.height / 2
                expected = {text: page.search_for(text)[0] * page.rotation_matrix for text in words}
                with build_result_doc_from_segments(
                    source, [[{"src_pno": 0, "y_min": 0, "y_max": height}]]
                ) as result:
                    output = result[0]
                    selected = {text for text, r in expected.items() if r.y1 < height}
                    self.assertEqual(set(output.get_text().split()), selected)
                    for text in selected:
                        actual = output.search_for(text)[0]
                        for a, b in zip(actual, expected[text]):
                            self.assertAlmostEqual(a, b, delta=.01)

    def test_mixed_width_keeps_wide_right_edge_without_scaling(self):
        with fitz.open() as source:
            source.new_page(width=300, height=520).insert_text((25, 75), "NARROW")
            source.new_page(width=640, height=520).insert_text((520, 75), "WIDE-RIGHT")
            with build_result_doc_from_segments(source, [[
                {"src_pno": 0, "y_min": 30, "y_max": 130},
                {"src_pno": 1, "y_min": 30, "y_max": 130},
            ]]) as result:
                self.assertEqual(result[0].rect.width, 640)
                self.assertEqual(result[0].get_text().split(), ["NARROW", "WIDE-RIGHT"])
                self.assertAlmostEqual(result[0].search_for("WIDE-RIGHT")[0].x0, 520)

    def test_rotated_crop_then_export_removes_the_original_masked_word(self):
        with tempfile.TemporaryDirectory() as directory, fitz.open() as source:
            page = source.new_page(width=500, height=760)
            for point, text in (((70, 180), "PRIVATE"), ((235, 160), "CUT"),
                                ((430, 180), "PUBLIC")):
                page.insert_text(point, text)
            page.set_rotation(90)
            r = page.search_for("PRIVATE")[0] * page.rotation_matrix
            cut = page.search_for("CUT")[0] * page.rotation_matrix
            top, bottom = cut.y0 - 3, cut.y1 + 3
            masks = crop_page_hits({"manual": [QRectF(r.x0, r.y0, r.width, r.height)]},
                                  top, bottom, page.rect.width, page.rect.height)
            crop_vertical_region_from_page(source, 0, top, bottom)
            page = source[0]
            rect = masks["manual"][0]
            page.add_redact_annot(fitz.Rect(rect.left(), rect.top(), rect.right(), rect.bottom()))
            page.apply_redactions()
            destination = Path(directory) / "cropped.pdf"
            save_verified_pdf(source, destination, {"garbage": 2, "clean": True}, {0: masks})
            with fitz.open(destination) as saved:
                self.assertEqual(saved[0].get_text().split(), ["PUBLIC"])


class CallbackTests(unittest.TestCase):
    def test_region_target_does_not_follow_the_reused_canvas(self):
        with fitz.open() as source, fitz.open() as other:
            source.new_page()
            source.new_page()
            other.new_page()
            entries = {0: {"manual": []}, 1: {"manual": []}}
            target = PdfRegionTarget.capture(source, entries, 0)
            self.assertIs(target.resolve(source, entries), entries[0])
            self.assertIsNone(target.resolve(other, entries))
            source[0].set_rotation(90)
            self.assertIsNone(target.resolve(source, entries))

    def test_already_queued_signal_cannot_mark_new_file_scanned(self):
        class Producer(QObject):
            page = pyqtSignal(int, list)

        app = QCoreApplication.instance()
        if app is None:
            from PyQt6.QtWidgets import QApplication
            app = QApplication(["pg-stability-tests"])
        worker = Producer()
        window = SimpleNamespace(active_worker=worker, _source_revision=object())
        apply = Mock()
        connect_current_worker(window, "active_worker", worker, worker.page, apply)
        worker.page.emit(0, [])
        app.processEvents()
        apply.assert_called_once_with(0, [])
        worker.page.emit(1, [])
        window._source_revision = object()
        app.processEvents()
        apply.assert_called_once()

    def test_picker_cancel_never_touches_current_document(self):
        window = SimpleNamespace(_handle_dropped_files=Mock(), _cleanup_before_open=Mock(),
                                 _cleanup_temp_file=Mock())
        with patch.object(QFileDialog, "getOpenFileNames", return_value=([], "")):
            MainWindow.open_pdf(window)
        window._handle_dropped_files.assert_not_called()
        window._cleanup_before_open.assert_not_called()
        window._cleanup_temp_file.assert_not_called()

    def test_damaged_file_cannot_pass_preflight(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "corrupt.pdf"
            path.write_bytes(b"not a readable PDF")
            with self.assertRaises(ValueError):
                check_import_candidate(path, "pdf")


class WordPreviewResourcesTests(unittest.TestCase):
    def test_preview_allowlist_and_document_rotation(self):
        resources = WordPreviewResources()
        with tempfile.TemporaryDirectory() as directory:
            resources.begin(directory)
            url = resources.set_document("original", "<p>synthetic</p>")
            self.assertTrue(resources.is_document(url))
            self.assertFalse(resources.is_document(QUrl.fromLocalFile(__file__)))
            self.assertFalse(resources.is_document(QUrl(url.toString() + "?query")))
            self.assertFalse(resources.add_image("../image.png"))
            self.assertFalse(resources.add_image("note.html"))
            self.assertTrue(resources.add_image("word_image_0001.png"))
            resources.clear()
            self.assertFalse(resources.contains(url))
