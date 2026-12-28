# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Synthetic scans exercise the magnifier worker without loading the OCR models."""
import unittest
from unittest.mock import Mock, patch

import cv2
import fitz
import numpy as np

from privacyguard.ocr.base import OCRResult
from privacyguard.ocr.scan_orientation import ScanFrame, rotate_edges
from privacyguard.ocr.search_content import cache_result
from privacyguard.ocr.search_watermark import SearchSupplements
from privacyguard.ocr.watermark_read import ReadPass
from privacyguard.workers.search_worker import DocSearchWorker


_READ = "privacyguard.ocr.watermark_read.read_interference"
_ENGINE = "privacyguard.ocr.rapidocr.RapidOCREngine"


def _line(y, text, turn=0):
    x, y, u, v = rotate_edges((10, y, 10+12*len(text), y+12), 180, 100, -turn % 360)
    return OCRResult(text, [[x, y], [u, y], [u, v], [x, v]], [], .98, "rapidocr", turn, .99)


def _pdf(turn=0, barrier=False):
    pixels = np.full((100, 180, 3), 255, dtype=np.uint8)
    if barrier:
        pixels[42:44, 0:170] = 0
    pixels = np.rot90(pixels, -turn//90)
    with fitz.open() as doc:
        page = doc.new_page(width=170, height=150)
        area = fitz.Rect(25, 30, 25+pixels.shape[1]/2, 30+pixels.shape[0]/2)
        page.insert_image(area, stream=cv2.imencode(".png", pixels)[1].tobytes())
        page.insert_text((10, 15), "PUBLIC")
        return doc.tobytes()


def _engine(rows):
    engine = Mock()
    engine.recognize.return_value = rows
    engine.recognize_lines.side_effect = lambda crops: [("", .2)]*len(crops)
    return engine


def _read(rows):
    return lambda image, *args, **kwargs: ReadPass(image, rows, 0., used=len(rows))


class TestSearchSupplement(unittest.TestCase):
    def search(self, data, query, cache, *, normalize=False, fails=False):
        worker = DocSearchWorker(data, query, cache, normalize=normalize)
        hits, errors, done = [], [], []
        worker.hit_signal.connect(lambda *hit: hits.append(hit))
        worker.error_signal.connect(errors.append)
        worker.finished_signal.connect(done.append)
        worker.run()
        if fails:
            self.assertEqual(len(errors), 1)
            self.assertNotIn("hidden", errors[0])
        else:
            self.assertFalse(errors, errors)
            self.assertEqual(done, [len(hits)])
        return hits

    def test_append_without_changing_originals_or_repeating_ocr(self):
        data, cache = _pdf(), {}
        primary = [_line(12, "原始文字"), _line(64, "找到材料")]
        extra = [_line(32, "相关材料"), _line(65, "找到材料"), _line(81, "１２３４")]
        engine = _engine(primary)
        with patch(_ENGINE, return_value=engine), patch(_READ, side_effect=_read(extra)) as reread:
            hits = self.search(data, "材料", cache)
            self.assertEqual([hit[-1] for hit in hits], [(42, 62, 12, 6), (42, 46, 12, 6)])
            self.assertEqual(cache[0]["text"], "原始文字\n找到材料")
            self.assertEqual(hits, self.search(data, "材料", cache))
            self.assertEqual(self.search(data, "1234", cache), [])
            self.assertEqual(self.search(data, "1234", cache, normalize=True)[0][2], "１２３４")
            self.assertEqual(self.search(data, "PUBLIC", cache)[0][2], "PUBLIC")
            self.assertEqual(engine.recognize.call_count, 1)
            reread.assert_called_once()
            self.assertEqual(reread.call_args.kwargs, {"max_rows": 4})
            self.assertNotIn("array(", repr(cache))

    def test_all_reading_directions_use_embedded_clip_offset(self):
        expected = {0: (42, 46, 12, 6), 90: (53, 47, 6, 12),
                    180: (86, 58, 12, 6), 270: (41, 91, 6, 12)}
        for turn, rect in expected.items():
            primary = [_line(y, "原始文字内容", turn) for y in (12, 64, 80)]
            with self.subTest(turn=turn), patch(_ENGINE, return_value=_engine(primary)), \
                    patch(_READ, side_effect=_read([_line(32, "相关材料")])) as reread:
                found, = self.search(_pdf(turn), "材料", {})
                self.assertEqual(found[-1], rect)
                self.assertEqual(reread.call_args.args[0].shape, (100, 180, 3))

    def test_text_layer_hit_retains_exact_position(self):
        with fitz.open(stream=_pdf(), filetype="pdf") as doc:
            page = doc[0]
            page.insert_text((30, 45), "ABC", fontsize=9)
            area, = page.search_for("ABC")
            data = doc.tobytes()
        extra = [_line(12, "ABC"), _line(76, "ABC")]
        for first in ("ABC", "无关文字"):
            with self.subTest(first=first), patch(_ENGINE, return_value=_engine([_line(12, first)])), \
                    patch(_READ, side_effect=_read(extra)):
                hits = self.search(data, "ABC", {})
                self.assertEqual([hit[-1] for hit in hits], [
                    (area.x0, area.y0, area.width, area.height), (30, 68, 18, 6)])
        # OCR locations can drift away from the source by a few pixels each.
        # Remember the first scan position after preferring the text layer.
        first, second = _line(12, "ABC"), _line(12, "ABC")
        for line, shift in ((first, 10), (second, 16)):
            line.box = [[x+shift, y] for x, y in line.box]
        with patch(_ENGINE, return_value=_engine([first])), patch(_READ, side_effect=_read([second])):
            self.assertEqual(len(self.search(data, "ABC", {})), 1)

    def test_separate_clips_cannot_cross_even_at_identical_origins(self):
        cache = {}
        with patch(_ENGINE, return_value=_engine([_line(12, "无关文字")])), \
                patch(_READ, side_effect=_read([_line(26, "请及时提")])):
            data = _pdf()
            self.assertFalse(self.search(data, "提交", cache))
        budget = SearchSupplements()
        frame = ScanFrame((25, 30, 115, 80))
        with patch(_READ, side_effect=_read([_line(46, "交材料")])):
            budget.read(np.zeros((100, 180, 3), np.uint8), frame, [], None, lambda: False)
        cache[0]["supplements"].extend(budget.records)
        self.assertFalse(self.search(data, "提交", cache))

    def test_no_scan_pass_on_mixed_directions(self):
        primary = [_line(26, "相关文字"), _line(46, "不同方向", 180)]
        with patch(_ENGINE, return_value=_engine(primary)), patch(_READ) as read:
            self.assertEqual(len(self.search(_pdf(), "文字", {})), 1)
            read.assert_not_called()

    def test_no_join_across_passes_or_table_divider(self):
        a, b = _line(26, "请及时提"), _line(46, "交材料")
        for primary, extra, barrier, expected in [
            ([a], [b], False, 0), ([b], [a], False, 0), ([a, b], [a, b], False, 1),
            ([_line(8, "其他内容")], [a, b], True, 0),
            ([_line(8, "其他内容")], [a, b], False, 1),
        ]:
            with self.subTest(extra=len(extra), barrier=barrier), \
                    patch(_ENGINE, return_value=_engine(primary)), patch(_READ, side_effect=_read(extra)):
                hits = self.search(_pdf(barrier=barrier), "提交", {})
                self.assertEqual(len(hits), expected)
                if hits:
                    self.assertEqual(hits[0][-1], ((48, 43, 6, 6), (30, 53, 6, 6)))

    def test_failure_and_cancellation_never_cache_partial_results(self):
        data = _pdf()
        for error in (RuntimeError("hidden"), InterruptedError()):
            cache = {}
            fails = isinstance(error, RuntimeError)
            with patch(_ENGINE, return_value=_engine([_line(12, "已有材料")])), \
                    patch(_READ, side_effect=error):
                hits = self.search(data, "材料", cache, fails=fails)
                self.assertEqual(len(hits), int(fails))
                self.assertNotIn(0, cache)

    def test_skipped_printed_row_blocks_false_wrap_in_rotated_clip(self):
        followup = [_line(26, "请及时提"), _line(46, "交材料")]
        for turn in (0, 90, 180, 270):
            primary = [_line(y, "其他文字", turn) for y in (8, 36, 72)]
            def read(image, *args, **kwargs):
                return ReadPass(image, followup, 0., used=2, _skipped=((42, 10, 62),))
            with self.subTest(turn=turn), patch(_ENGINE, return_value=_engine(primary)), \
                    patch(_READ, side_effect=read):
                cache, data = {}, _pdf(turn)
                self.assertFalse(self.search(data, "提交", cache))
                self.assertEqual(len(self.search(data, "材料", cache)), 1)

    def test_page_budget_counts_failed_crops_and_uncertain_frames_are_skipped(self):
        frame = ScanFrame((10, 20, 100, 70))
        image = np.zeros((100, 180, 3), dtype=np.uint8)
        budget = SearchSupplements()
        with patch(_READ, return_value=ReadPass(image, [], 0., used=3)) as read:
            budget.read(image, ScanFrame(frame.clip, uncertain=True), [], None, lambda: False)
            self.assertFalse(read.called)
            for _ in range(3):
                budget.read(image, frame, [], None, lambda: False)
            self.assertEqual([c.kwargs["max_rows"] for c in read.call_args_list], [4, 1])
        budget = SearchSupplements()
        large = np.broadcast_to(image[0, 0], (2000, 2000, 3))
        with patch(_READ, return_value=None) as read:
            for pixels in (large, large, image, image):
                budget.read(pixels, frame, [], None, lambda: False)
            self.assertEqual([c.args[0].shape for c in read.call_args_list], [large.shape, image.shape])

    def test_cache_limit_counts_extras(self):
        cache = {}
        record = {"text": "a"*(4*1024*1024-1), "supplements": [{"text": "ab"}]}
        cache_result(cache, 0, record)
        self.assertNotIn(0, cache)
