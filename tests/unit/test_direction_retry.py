# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""The OCR result, the preview and the worker must agree on the original page."""
import re
import unittest
from unittest.mock import Mock, patch

import cv2
import fitz
import numpy as np

from privacyguard.ocr.base import OCRResult
from privacyguard.ocr.direction_retry import (
    DirectionBudget, _empty_proposal, _same_endpoint, match_guard, scan_views,
)
from privacyguard.ocr.glyph_bounds import native_bounds, ruled_bounds
from privacyguard.ocr.scan_orientation import (ScanFrame, coherent_page, implausible_width,
                                               read_selection, rotate_edges)
from privacyguard.ocr.search_content import cache_result, ocr_search_regions
from privacyguard.ocr.wrapped_search import consume_same_position, search_bounds
from privacyguard.utils.scan_state import ScanProgress, direction_message, direction_pages


def _row(y, text, turn=90, *, confidence=.99, vote=None):
    x, top, u, v = rotate_edges((10, y, 10+12*len(text), y+12), 180, 100, -turn % 360)
    return OCRResult(text, [[x, top], [u, top], [u, v], [x, v]], [], confidence,
                     "rapidocr", turn if vote is None else vote, .99)


def _lines(turn):
    return [_row(y, text, turn) for y, text in
            [(10, "这是第一行的内容"), (26, "请及时提"), (58, "请核对表格内容")]]


def _scan(image, records, read, issue=None, **kwargs):
    return scan_views(image, records, (0, 0, *image.shape[1::-1]), read,
                      kwargs.pop("budget", DirectionBudget()), kwargs.pop("stop", lambda: False),
                      issue or Mock(), **kwargs)


class TestDirectionRetry(unittest.TestCase):
    def test_short_perpendicular_fragments_do_not_veto_a_column_retry(self):
        image = np.full((180, 100, 3), 250, np.uint8)
        grid = [_row(8+i*15, "甲乙丙丁戊", 0, vote=180) for i in range(8)]
        first = grid + [_row(6, "甲乙", 90)]
        second = [_row(8+i*16, c*8, 0) for i, c in enumerate("甲乙丙丁戊")]
        read = Mock(return_value=second)
        [(frame, rows)] = _scan(image, first, read)
        self.assertEqual((frame.turn, rows), (90, second))
        read.assert_called_once()
        # An existing keyword still takes priority over a more regular grid.
        guard = match_guard([("甲乙", re.compile("甲乙"))], [])
        notes = []
        guarded = _scan(image, first, read, notes.append, protected=guard)
        self.assertTrue(notes)
        self.assertEqual(sum(len(rows) for _, rows in guarded), len(first))
        self.assertGreater(len(guarded), 1)

    def test_long_mixed_rows_prevent_the_new_column_retry(self):
        from privacyguard.ocr.direction_retry import _proposal

        grid = [_row(8+i*15, "甲乙丙丁戊", 0, vote=180) for i in range(8)]
        self.assertNotEqual(_proposal(grid + [_row(6, "甲乙丙丁", 90)], False), (90, "columns"))

    def test_ordinary_landscape_and_photo_do_not_trigger_more_work(self):
        read = Mock(side_effect=AssertionError)
        pixels = np.full((100, 180, 3), 245, np.uint8)
        for records in (_lines(0), [], [_row(10, "示例", 0)]):
            [(frame, _)] = _scan(pixels, records, read)
            self.assertEqual(frame.turn, 0)
        self.assertIsNone(_empty_proposal(np.random.default_rng(1).integers(
            0, 256, (210, 380, 3), dtype=np.uint8)))
        read.assert_not_called()

    def test_empty_but_readable_lines_get_one_bounded_retry_or_a_warning(self):
        paper = np.full((100, 180, 3), 255, np.uint8)
        for row in (8, 22, 36, 50):
            for x in range(10, 130, 12):
                cv2.rectangle(paper, (x, row), (x+7, row+10), (0, 0, 0), 1)
        sideways = np.ascontiguousarray(np.rot90(paper, -1))
        self.assertEqual(_empty_proposal(sideways), (90, "empty"))
        read = Mock(return_value=_lines(0))
        [(frame, rows)] = _scan(sideways, [], read)
        self.assertEqual((frame.turn, len(rows)), (90, 3))
        read.assert_called_once()
        notes = []
        [(frame, rows)] = _scan(sideways, [], lambda _: [], notes.append)
        self.assertTrue(frame.uncertain)
        self.assertFalse(rows)
        self.assertTrue(notes)

    def test_missing_line_has_evidence_before_it_is_retried(self):
        upright = np.full((100, 180, 3), 255, np.uint8)
        lines = _lines(270)
        lines[1] = _row(26, "请在周末前提", 270)
        read = Mock(return_value=[_row(10, "这是第一行的内容", 0),
                                  _row(26, "请在周末前提", 0), _row(42, "交", 0),
                                  _row(58, "请核对表格内容", 0)])
        _scan(np.rot90(upright), lines, read)
        read.assert_not_called()
        upright[41:48, 12:15] = 0
        [(frame, rows)] = _scan(np.rot90(upright), lines, read)
        self.assertEqual((frame.turn, rows[2].text), (270, "交"))
        read.assert_called_once()

    def test_different_endpoint_requires_coincident_boxes_and_strong_support(self):
        image = np.zeros((180, 100, 3), np.uint8)
        before = _lines(90) + [_row(42, "甲", 90, confidence=.84, vote=0)]
        after = _lines(0) + [_row(42, "乙", 0)]
        self.assertTrue(_same_endpoint(before, after, 90, image))
        self.assertFalse(_same_endpoint(before, after[:-1]+[_row(70, "乙", 0)], 90, image))
        self.assertFalse(_same_endpoint(before, after[:-1]+[_row(42, "乙", 0, confidence=.93)], 90, image))
        self.assertFalse(_same_endpoint(before, after[1:], 90, image))
        before[-1].confidence = .99
        self.assertFalse(_same_endpoint(before, after, 90, image))

    def test_first_literal_rule_and_name_are_never_traded_for_more_text(self):
        before = [_row(1, "甲甲123张三")]
        after = [_row(1, "甲乙456李四")]
        for args in (([("甲", re.compile("甲"))], []), ([], [r"\d+"]), ([], [], {"张三"})):
            guard = match_guard(*args)
            self.assertTrue(guard(before, after))
            self.assertFalse(guard(before, before))

    def test_retry_must_not_sacrifice_the_second_half_of_a_wrapped_term(self):
        guard = match_guard([("提交", re.compile("提交"))], [])
        for turn in (0, 90, 180, 270):
            before = _lines(turn) + [_row(42, "交", turn)]
            self.assertTrue(guard(before[::-1], _lines(0) + [_row(42, "文", 0)]))
            self.assertFalse(guard(before, _lines(0) + [_row(42, "交", 0)]))
            self.assertFalse(guard(before, [_row(10, "请及时提交", 0)]))

    def test_budget_and_cancel_preserve_the_first_pass(self):
        budget = DirectionBudget()
        tiny = np.zeros((15, 25, 3), np.uint8)
        self.assertTrue(all(budget.take(tiny) for _ in range(3)))
        self.assertFalse(budget.take(tiny))
        self.assertFalse(DirectionBudget().take(np.broadcast_to(0, (3000, 2400, 3))))
        source = np.zeros((180, 100, 3), np.uint8)
        rows = [_row(y, "这是可靠的原文") for y in (10, 32, 57)]
        bad = Mock(side_effect=RuntimeError)
        notes = []
        [(frame, found)] = _scan(source, rows, bad, notes.append, preprocess=lambda im: im)
        self.assertEqual((frame.turn, len(found)), (90, 3))
        self.assertTrue(notes)
        with self.assertRaises(InterruptedError):
            _scan(source, rows, bad, stop=lambda: True, preprocess=lambda im: im)
        bad.assert_called_once()


class TestDirectionSearch(unittest.TestCase):
    def test_image_clips_with_different_axes_and_text_layer(self):
        from privacyguard.workers.ocr_worker import OCRWorker
        from privacyguard.workers.search_worker import DocSearchWorker

        with fitz.open() as doc:
            page = doc.new_page(width=240, height=230)
            page.insert_text((10, 15), "PUBLIC")
            image = np.full((100, 180, 3), 255, np.uint8)
            image[-5:-2, 8:16] = 37
            for x, y, turn in ((15, 25, 0), (130, 100, 90)):
                pixels = np.rot90(image, -turn//90)
                height, width = pixels.shape[:2]
                area = fitz.Rect(x, y, x+width/2, y+height/2)
                page.insert_image(area, stream=cv2.imencode(".png", pixels)[1].tobytes())
            data = doc.tobytes()
        engine = Mock(enable_char_boxes=False)
        engine.recognize.side_effect = lambda a: _lines(90 if a.shape[0] > a.shape[1] else 0)
        engine.recognize_lines.side_effect = lambda crops: [("", .2)]*len(crops)
        with patch("privacyguard.ocr.rapidocr.RapidOCREngine", return_value=engine):
            results, meta, errors = [], [], []
            worker = OCRWorker("", [], False, "第一", 2, 0, 0, pdf_bytes=data)
            worker.page_result_signal.connect(lambda _, values: results.extend(values))
            worker.error_signal.connect(errors.append)
            worker.finished_signal.connect(meta.append)
            worker.run()
            self.assertFalse(errors)
            self.assertEqual(len(results), 2)
            self.assertFalse(meta[0]["__scan_meta__"]["directions"][0]["whole"])
            for hit in results:
                center = (172, 123) if hit.get("reading_turn") == 90 else (38, 33)
                self.assertTrue(hit["rect"].contains(*center))
            cache = {}
            for _ in range(2):
                hits = []
                search = DocSearchWorker(data, "第一", cache)
                search.hit_signal.connect(lambda *args: hits.append(args[-1]))
                search.error_signal.connect(errors.append)
                search.run()
                self.assertFalse(errors)
                self.assertEqual(len(hits), 2)
                # Two 12-pixel characters precede the term, at 2 px/pt.
                self.assertEqual(sorted(hits), [(32., 30., 12., 6.), (169., 117., 6., 12.)])
            self.assertEqual(engine.recognize.call_count, 4)

    def test_rotated_clip_caches_even_without_recovered_lines(self):
        image = np.full((180, 100, 3), 245, np.uint8)
        engine = Mock()
        engine.recognize.return_value = _lines(90)
        regions = []
        with fitz.open() as doc:
            page = doc.new_page(width=130, height=160)
            page.insert_image(fitz.Rect(25, 30, 75, 120), stream=cv2.imencode(".png", image)[1].tobytes())
            text, spans = ocr_search_regions(page, engine, mixed=True, regions=regions)
        cache = {}
        cache_result(cache, 0, dict(text=text, spans=spans, regions=regions))
        self.assertIn(0, cache)
        self.assertEqual(search_bounds(cache[0], text.index("第一"), "第一"), (64., 47., 6., 12.))
        legacy = dict(text="原文", spans=[(0, 2, (3, 4, 5, 6))])
        self.assertEqual(search_bounds(legacy, 0, "原"), (3, 4, 5, 6))

    def test_only_one_matching_text_layer_occurrence_is_removed(self):
        hits = [("", "文字", "", (20, 20, 30, 15))]
        self.assertFalse(consume_same_position(hits, "文字", (49, 20, 30, 15)))
        self.assertFalse(consume_same_position(hits, "其他", (20, 20, 30, 15)))
        self.assertTrue(consume_same_position(hits, "文字", (18, 19, 33, 19)))
        self.assertFalse(consume_same_position(hits, "文字", (18, 19, 33, 19)))

    def test_mixed_and_uncertain_pages_cannot_be_turned_in_bulk(self):
        tracker = ScanProgress()
        tracker.direction(0, ScanFrame((0, 0, 12, 12), 90), whole=True)
        tracker.direction(0, ScanFrame((0, 0, 12, 12), 180), whole=True)
        data = {0: {"_direction": tracker.directions[0]},
                1: {"_direction": {"turn": 42, "review": False, "whole": True}}}
        self.assertEqual(list(direction_pages(data)), [0])
        self.assertTrue(direction_pages(data)[0]["review"])
        self.assertFalse(direction_pages(data)[0]["whole"])
        self.assertIn("第 1 页", direction_message(data, warn_only=True))


class TestNativeEdges(unittest.TestCase):
    def test_touching_tips_keep_the_inside_pixel_on_both_grids(self):
        from privacyguard.ocr.glyph_bounds import _centre_gutter, _native_edge

        # Outside ink continues to the left. An inside tip touches its fringe.
        gray = np.full((20, 8), 242, np.uint8)
        gray[3, 1:5] = [20, 130, 231, 236]
        gray[8, 1:5] = [21, 135, 124, 94]
        cut = _native_edge(gray, 2.)
        self.assertEqual(cut, 3)
        for scale in (.5, 1., 2., 4., 8.):
            adjusted = _centre_gutter(gray, cut, 2., scale)
            self.assertTrue(3 < adjusted < 3.5)
            self.assertLess((adjusted-cut)/scale*240/72, .5)
            self.assertEqual(_centre_gutter(gray, cut, cut, scale), cut)
        self.assertEqual(_centre_gutter(gray, cut, 2., 0.), cut)
        gray[8, 1:5] = [230, 32, 24, 60]
        self.assertEqual(_native_edge(gray, 2.), 2.)

    def test_weak_page_or_collapsed_box_does_not_get_a_free_pass(self):
        from PyQt6.QtCore import QRectF
        credible = ScanFrame((0, 0, 10, 10), 90)
        other = ScanFrame(credible.clip, 270, uncertain=True)
        page = [(credible, [_row(1, "这是一行正文")]*9), (other, [_row(1, "附注")])]
        self.assertTrue(coherent_page(page))
        self.assertFalse(coherent_page([(credible, _lines(90)), page[1]]))
        self.assertFalse(coherent_page([page[0], (ScanFrame(other.clip), page[1][1])]))
        self.assertTrue(implausible_width(QRectF(0, 0, 24, 3), 90, "示例词"))
        self.assertFalse(implausible_width(QRectF(0, 0, 24, 69), 90, "示例词"))

    def test_hand_selection_needs_two_agreeing_reads_of_one_row(self):
        engine = Mock()
        engine.classify_lines.return_value = [("0", .99)]
        engine.recognize_lines.return_value = [("测试用", .99)]*2
        pixels = np.full((30, 90, 3), 255, np.uint8)
        for i in (4, 33, 62):
            cv2.rectangle(pixels, (i, 3), (i+22, 26), (0, 0, 0), 2)
        self.assertEqual(read_selection(np.rot90(pixels, -1), [], engine), ("测试用", 90))
        engine.classify_lines.return_value = [("180", .99)]
        self.assertEqual(read_selection(pixels, [], engine), ("测试用", 180))
        engine.recognize_lines.return_value = [("其他", .999), ("测试用", .99)]
        self.assertEqual(read_selection(pixels, [], engine), ("", 0))
        engine.recognize_lines.side_effect = RuntimeError
        self.assertEqual(read_selection(pixels, [_row(0, "字", 0)], engine), ("字", 0))
        engine.reset_mock()
        pixels[10:21] = 255
        self.assertEqual(read_selection(pixels, [], engine), ("", 0))
        engine.classify_lines.assert_not_called()

    def test_tall_single_glyph_only_trims_between_clear_gutters(self):
        crop = np.full((136, 104, 3), 255, np.uint8)
        for y in (14, 51, 88):
            cv2.rectangle(crop, (39, y), (65, y+31), (25, 25, 25), 1)
        box = (36, 36, 69, 99)
        measured = native_bounds(crop, box, "字")
        self.assertIsNotNone(measured)
        self.assertTrue(46 <= measured[1] <= 51 and 83 <= measured[3] <= 87)
        crop[:, 41] = 0
        self.assertIsNone(native_bounds(crop, box, "字"))

    def test_ruling_is_not_a_letter_or_an_excuse_to_clip_a_stroke(self):
        crop = np.full((48, 88, 3), 255, np.uint8)
        for x in (11, 32, 53, 75):
            cv2.rectangle(crop, (x, 13), (x+17, 32), (0, 0, 0), 1)
        box = (14, 10, 76, 36)
        self.assertIsNone(ruled_bounds(crop, box, "示例词"))
        crop[:, 35] = 15
        crop[33:, 32] = 15
        edges = ruled_bounds(crop, box, "示例词")
        self.assertIsNotNone(edges)
        self.assertLessEqual(edges[0], 11)
        self.assertTrue(71 <= edges[2] < 75)
        self.assertTrue(edges[1] <= 13 and edges[3] >= 33)
        crop[:, 23:45, 0] = 255
        crop[:, 23:45, 1:] = 7
        self.assertIsNone(ruled_bounds(crop, box, "示例词"))
